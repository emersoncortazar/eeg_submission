"""Read-only quotes and the matching check made again under the rental write lock.

The scarce resource here is one joined machine for the session. Rank only by its
operator's rate after checking the job. Never scale a cloud GPU benchmark into a
machine measurement or compare training steps between Python and a browser.
"""
import hashlib
import hmac
import json
import math
from collections import Counter
from datetime import timedelta

from .. import settings
from ..capacity.routes import arrived, can_serve
from ..common import Fail, iso, now
from . import dispatch, jobs
from .registry import is_up


def _request(body):
    kind, seconds = body.get("kind"), body.get("seconds")
    model, feel, sample = body.get("model_id"), body.get("feel", "any"), body.get("sample", "short")
    if kind not in ("train", "answer"):
        raise Fail(400, "Choose a short text task or a training run.", "bad_kind")
    if kind == "train":
        if type(seconds) is not int or not 5 <= seconds <= settings.RENT_TRAIN_MAX_S:
            raise Fail(400, f"Choose from 5 to {settings.RENT_TRAIN_MAX_S} seconds.", "bad_seconds")
        if model is not None or feel != "any":
            raise Fail(400, "Training uses the built-in task.", "bad_kind")
        sample = None
    else:
        if model is not None and (not isinstance(model, str) or not model.strip() or len(model) > 200):
            raise Fail(400, "Choose a model on a connected machine.", "bad_model")
        if not isinstance(feel, str) or feel not in dispatch.TARGET_MS:
            raise Fail(400, "Choose a speed for the answer.", "bad_feel")
        if sample not in ("short", "long"):
            raise Fail(400, "Choose a short or long request.", "bad_sample")
        seconds = None
    return dict(kind=kind, seconds=seconds, model_id=model, feel=feel, sample=sample)


def _tests(con, sample):
    # The two self-tests post short and long medians in sequence. Never average
    # sizes, mix models or substitute published speeds for this machine's test.
    speeds, labels = {}, {}
    for row in con.execute(
        "SELECT t.chip_id, t.model_id, t.ms_per_token, t.source_note FROM measurements t "
        "JOIN machines m ON m.chip_id = t.chip_id AND t.id > m.test_after_id "
        "WHERE t.source = 'measured' AND (t.batch IS NULL OR t.batch = 1) ORDER BY t.id"
    ):
        key = row["chip_id"], row["model_id"]
        ms, note = row["ms_per_token"], str(row["source_note"] or "")
        if note == "did not fit":
            speeds.pop(key, None)
            labels.pop(key, None)
            continue
        if not isinstance(ms, (int, float)) or not math.isfinite(ms) or ms <= 0 or not math.isfinite(1000 / ms):
            continue
        label = "short" if "short request" in note else "long" if "long request" in note else "single"
        if label == sample or labels.get(key) != sample:
            speeds[key], labels[key] = ms, label
    return speeds, labels


def _rank(con, request, ends_at):
    start = iso(now())
    free = {m["id"] for m in dispatch.free_machines(con)}
    reserved = {r[0] for r in con.execute(
        "SELECT machine_id FROM placements WHERE start < ? AND end > ?", (ends_at, start))}
    answer = request["kind"] == "answer"
    sp, labels = _tests(con, request["sample"]) if answer else ({}, {})
    target = dispatch.TARGET_MS[request["feel"]]
    wanted = request["model_id"]
    counts, ranked, models = Counter(), [], set()
    for row in con.execute("SELECT * FROM machines WHERE agent_token IS NOT NULL ORDER BY id"):
        m = dict(row)
        if not is_up(m):
            continue
        mid, chip, rate = m["id"], m["chip_id"], m["operator_price_per_hour"]
        tested = sorted(x for x in jobs.models_of(m) if x and (chip, x) in sp) if answer and can_serve(m) else []
        models.update(tested)
        if mid not in free or mid in reserved or m["agent_status"] != "idle" or not arrived(m, start):
            counts["busy"] += 1
            continue
        if target is not None:
            tested = [x for x in tested if labels[chip, x] in (request["sample"], "single")]
        if answer and (not tested or (wanted and wanted not in tested)):
            counts["untested"] += 1
            continue
        # Ask the same dispatcher used by /jobs. Try model ids in a stable
        # order so we never rank the speeds of two different models.
        candidates = ([wanted] if wanted else tested) if answer else [None]
        rejected = "loaded"
        if not answer and dispatch.unfit(m, None):
            counts["loaded"] += 1
            continue
        for candidate in candidates:
            chosen, model, _ = dispatch.choose({**request, "model_id": candidate, "target_ms": target}, [m], sp)
            if not chosen:
                continue
            # The general queue may relax a speed target. A quote must not.
            if target is not None and sp[chip, model] > target:
                rejected = "slow"
                continue
            break
        else:
            counts[rejected] += 1
            continue
        if rate is None or not 0 <= rate <= 10000:
            counts["unpriced"] += 1
            continue
        terms = {**request, "machine_id": mid, "model_id": model, "minutes": settings.RENT_MINUTES,
                 "price_per_hour": rate}
        # A new registration can reuse the same name and id. Its old offer is invalid.
        terms["revision"] = _revision(m, terms)
        hardware = m["reported_chip"]
        row = {"name": m["reported_name"], "model_id": model, "quote": terms,
               "chip": hardware if isinstance(hardware, str) else None,
               "tokens_per_s": round(1000 / sp[chip, model], 2) if model else None,
               "test": labels.get((chip, model))}
        ranked.append((m, row))
    ranked.sort(key=lambda item: (item[0]["operator_price_per_hour"], item[0]["id"]))
    counts["available"] = len(ranked)
    return ranked, counts, sorted(models)


def _revision(machine, terms):
    payload = json.dumps({k: v for k, v in terms.items() if k != "revision"}, sort_keys=True)
    return hmac.new(machine["agent_token"].encode(), payload.encode(), hashlib.sha256).hexdigest()


def same_registration(machine, terms):
    return bool(machine["agent_token"]) and hmac.compare_digest(
        terms["revision"].encode(), _revision(machine, terms).encode())


def preview(con, body):
    request = _request(body)
    end = iso(now() + timedelta(minutes=settings.RENT_MINUTES))
    ranked, counts, models = _rank(con, request, end)
    return {"best": ranked[0][1] if ranked else None, "models": models, "counts": dict(counts),
            "minutes": settings.RENT_MINUTES, "idle_seconds": settings.RENT_IDLE_S, "limits_ms": dispatch.TARGET_MS,
            "alternatives": [{"name": row["name"], "price_per_hour": m["operator_price_per_hour"],
                              "model_id": row["model_id"]} for m, row in ranked[1:4]]}


def reserve(con, body, *, ends_at):
    """Never accept an offered price as authoritative. No changes to the rental yet."""
    q = body.get("quote")
    bad = Fail(400, "Request a new machine quote first.", "bad_quote")
    changed = Fail(409, "That machine or rate changed. Review the new recommendation before renting.", "quote_changed")
    if not isinstance(q, dict) or type(q.get("machine_id")) is not int or not isinstance(q.get("revision"), str):
        raise bad
    request = _request(q)
    if (request["kind"] != body.get("kind") or request["seconds"] != body.get("seconds")
            or type(q.get("price_per_hour")) not in (int, float) or not 0 <= q["price_per_hour"] <= 10000
            or (request["kind"] == "answer" and not request["model_id"])):
        raise bad
    if not 0 < q["machine_id"] < 2**63:
        raise bad
    old = con.execute("SELECT agent_token FROM machines WHERE id = ?", (q["machine_id"],)).fetchone()
    # JSON.stringify turns 0.0 into 0. Restore the column's numeric type before verifying.
    q = {**q, "price_per_hour": float(q["price_per_hour"])}
    if not old or q.get("minutes") != settings.RENT_MINUTES or not same_registration(old, q):
        raise changed
    ranked, _, _ = _rank(con, request, ends_at)
    for m, row in ranked:
        switched = m["id"] != q["machine_id"]
        if switched and body.get("allow_switch") is not True:
            continue
        if m["operator_price_per_hour"] > q["price_per_hour"]:
            break
        reason = ("We switched before starting to another eligible machine at the same or a lower rate."
                  if switched else "This machine met your requirements at the rate you approved or less.")
        return m, row["model_id"], reason, row["quote"]
    raise changed
