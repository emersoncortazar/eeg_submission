import json
from contextlib import closing
from dataclasses import asdict
from pathlib import Path

from .. import db, settings
from ..agents import dispatch, jobs
from ..capacity.routes import can_serve
from ..common import Fail
from .availability import available_counts
from .memory import fits, kv_memory_gb, model_memory_gb
from .pricing import prices
from .traffic import make_slices
from .workload import Workload

DATA = Path(__file__).resolve().parents[2] / "data" / "models.json"
MODELS = {m["id"]: m for m in json.loads(DATA.read_text())["models"]}


def read_form(body):
    form = body.get("form")
    if not isinstance(form, dict):
        raise Fail(400, "Use the five questions to request a match.", "need_form")
    try:
        term = {k: body[k] for k in ("start", "periods") if k in body}
        w = Workload(**(form | term))
    except (TypeError, ValueError, OverflowError):
        raise Fail(400, "Check the model, token counts, dates and speed targets.", "bad_form")

    mid = w.model_id
    spec = MODELS.get(mid)
    if not spec:
        raise Fail(400, "Try llama3.2:1b or qwen2.5:0.5b.", "unknown_model")
    if w.kind in ("train", "finetune") or w.context_tokens > spec["max_context"]:
        raise Fail(400, "Choose an inference task within the model context limit.", "bad_task")

    return w, spec


def live_match(body, who):
    w, spec = read_form(body)
    mid = w.model_id
    if mid not in dispatch.MODEL_SIZE:
        raise Fail(400, "This model is not supported on joined machines.", "unknown_model")
    params, width = dispatch.MODEL_SIZE[mid]
    weights = model_memory_gb(params, width)
    cache = kv_memory_gb(w.users_at_peak, w.context_tokens, spec["layers"], spec["kv_heads"], spec["head_dim"])
    total = weights + cache
    free = available_counts(w, who)
    with closing(db.connect()) as con:
        machines = dispatch.free_machines(con)
        tests = {r["chip_id"]: r for r in con.execute(
            "SELECT * FROM measurements WHERE source='measured' AND model_id=? ORDER BY id", (mid,))}

    eligible, speeds, costs = [], {}, {}
    slices = list(make_slices(w))
    for m in machines:
        key = m["chip_id"]
        if not m["agent_token"] or not free.get(key) or not can_serve(m):
            continue
        if mid not in jobs.models_of(m) or dispatch.unfit(m, mid):
            continue
        share = 1 if m["has_nvidia"] else settings.MACHINE_USABLE_MEMORY
        room = dispatch.free_gb(m)
        if m["memory_gb"] is not None and not fits(m["memory_gb"] * share, total):
            continue
        if room is not None and room < total:
            continue
        r = tests.get(key)
        if not r or not 0 < (r["ms_per_token"] or 0) <= w.ms_per_token:
            continue
        if (r["first_token_s"] or 0) <= 0 or (r["input_tokens"] or 0) <= 0:
            continue
        ms = r["ms_per_token"]
        prefill = r["first_token_s"] / r["input_tokens"]
        if not 0 < prefill * w.input_tokens <= w.first_token_s:
            continue
        load = sum(s.requests_per_s * (prefill * s.input_tokens + ms * s.output_tokens / 1000) for s in slices)
        if not 0 < load <= 1:
            continue
        quote = prices({key: 1}, {key: m["operator_price_per_hour"]}, w.periods)
        monthly = quote["per_month"]
        if w.budget_per_month is not None and (monthly is None or monthly > w.budget_per_month):
            continue
        eligible.append(m)
        speeds[key, mid] = ms
        costs[key] = quote

    if not eligible:
        raise Fail(409, "No free, tested machine in your allocation meets this request.", "no_match")
    priced = all(m["operator_price_per_hour"] is not None for m in eligible)
    pool = eligible
    if priced:
        low = min(m["operator_price_per_hour"] for m in eligible)
        pool = [m for m in eligible if m["operator_price_per_hour"] == low]
    job = dict(kind="answer", model_id=mid, target_ms=w.ms_per_token)
    best, _, why = dispatch.choose(job, pool, speeds)
    if not best:
        raise Fail(409, "No machine meets these targets.", "no_match")
    if priced:
        why = "This is the lowest hourly price among the machines that qualify."

    def card(m, label, reason):
        key = m["chip_id"]
        gpu = dict(chip=m["reported_name"], chip_id=key, count=1)
        if m["memory_gb"] is None:
            reason += " Memory was not reported. Full context fit is unverified."
        return dict(label=label, available=True, model_id=mid, gpus=[gpu], reason=reason,
                    ms_per_token=dict(value=speeds[key, mid], tag="measured"), free_from=None,
                    rests_on="Latest test of this model on this machine", working=[], **costs[key])

    options = [card(best, "Recommended", why)]
    fastest = min(eligible, key=lambda m: speeds[m["chip_id"], mid])
    if speeds[fastest["chip_id"], mid] < speeds[best["chip_id"], mid]:
        options.append(card(fastest, "Faster", "This machine had the shortest measured time per token."))
    memory = dict(model_gb=round(weights, 3), users_gb=round(cache, 3), total_gb=round(total, 3), tag="calculated")
    bits = int(width * 8)
    return dict(form=asdict(w) | {"bits": bits}, memory=memory, options=options, by_habit=None, questions=[],
                assumptions=[f"Using the team's {bits}-bit setting for this model.",
                             "Prompt time is estimated from the latest speed test."],
                working=[f"Assumed usable share of shared memory is {settings.MACHINE_USABLE_MEMORY:.0%}.",
                         f"Assume one request every {settings.SECONDS_BETWEEN_REQUESTS} seconds per user.",
                         f"Machines sized to run at {settings.CAPACITY_USED:.0%} of what they can carry."])
