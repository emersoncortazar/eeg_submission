"""The data center's dispatcher: a job is sent in, the right free machine is chosen, and the job runs there.

Two kinds of job can be sent:
  answer  one question for a model. A machine is ruled out if it has no tested model, too little free memory for it, or
          a processor that is already full. Of the rest, machines that run the model on the graphics chip come first;
          then the slowest one that is fast enough, so faster ones stay free.
  train   the built-in training task for a number of seconds. Placed on a machine that cannot serve a model if there
          is one, so the machines that can serve stay free for answering.

A job with no free machine waits in line and is placed as soon as one frees up. The choice and its reason are stored
with the job, in plain words. A machine still never runs anything sent to it: an answer job names a model the machine
already has and carries only the question; a train job carries only a length.
"""
import json
from datetime import timedelta

from .. import settings
from ..common import Fail, iso, now
from ..matcher.memory import model_memory_gb
from . import jobs
from .registry import is_up, view

TARGET_MS = {"any": None, "relaxed": settings.TARGET_RELAXED_MS, "normal": settings.TARGET_NORMAL_MS,
             "fast": settings.TARGET_FAST_MS}


# Size of each model as our machines serve it: parameters from its model card, and bytes for each number.
MODEL_SIZE = {"llama3.2:1b": (1.23e9, 1.0), "llama3.2:3b": (3.21e9, 0.5), "qwen2.5:0.5b": (0.49e9, 0.5),
              "qwen2.5:1.5b": (1.54e9, 0.5), "gemma2:2b": (2.61e9, 0.5), "phi3:mini": (3.82e9, 0.5)}


def needs_gb(model: str | None) -> float | None:
    return round(model_memory_gb(*MODEL_SIZE[model]), 1) if model in MODEL_SIZE else None


def live(m: dict) -> dict:
    return json.loads(m.get("live") or "{}")


def free_gb(m: dict) -> float | None:
    """Memory not in use right now, or None when the machine cannot tell us."""
    used = live(m).get("memory_pct")
    return None if m.get("memory_gb") is None or used is None or m.get("has_nvidia") else round(m["memory_gb"] * (1 - used / 100), 1)


def unfit(m: dict, model: str | None) -> str | None:
    """Why this machine should not run this model right now, or None. What a machine cannot report never rules it out."""
    room, need = free_gb(m), needs_gb(model)
    if room is not None and need is not None and need > room:
        return f"Needs about {need} GB of memory and only {room} GB is free."
    busy = live(m).get("processor_pct")
    if busy is not None and busy >= settings.BUSY_PCT:
        return f"Its processor is already {busy:.0f}% in use."
    return None


def on_gpu(m: dict) -> bool:
    return live(m).get("runs_on") == "gpu"


def send(con, body: dict) -> list[int]:
    kind, copies = body.get("kind"), body.get("copies", 1)
    if kind not in ("answer", "train"):
        raise Fail(400, "Choose a job: a question for a model, or a training run.", "bad_kind")
    if not isinstance(copies, int) or not 1 <= copies <= settings.SEND_MAX_COPIES:
        raise Fail(400, f"Send between 1 and {settings.SEND_MAX_COPIES} at a time.", "bad_copies")
    prompt = model = target = seconds = None
    if kind == "answer":
        prompt = str(body.get("prompt") or "").strip()[:2000]
        if not prompt:
            raise Fail(400, "Type the question to send.", "no_prompt")
        feel = body.get("feel", "any")
        if feel not in TARGET_MS:
            raise Fail(400, "Choose how fast it must be: any, relaxed, normal or fast.", "bad_feel")
        target, model = TARGET_MS[feel], (str(body.get("model_id") or "").strip() or None)
    else:
        seconds = body.get("seconds")
        if not isinstance(seconds, int) or not 5 <= seconds <= settings.TRAIN_MAX_S:
            raise Fail(400, f"Choose how long to train, from 5 to {settings.TRAIN_MAX_S} seconds.", "bad_seconds")
    ids = [con.execute("INSERT INTO jobs (kind, status, model_id, any_model, prompt, seconds, target_ms, created_at, note)"
                       " VALUES (?, 'waiting', ?, ?, ?, ?, ?, ?, 'Waiting for a free machine.')",
                       (kind, model, int(model is None), prompt, seconds, target, iso(now()))).lastrowid for _ in range(copies)]
    place(con)
    return ids


def speeds(con) -> dict:
    """{(machine chip id, model): average measured milliseconds for each token}"""
    return {(r["chip_id"], r["model_id"]): r["ms"] for r in con.execute(
        "SELECT chip_id, model_id, AVG(ms_per_token) ms FROM measurements WHERE ms_per_token IS NOT NULL GROUP BY 1, 2")}


def free_machines(con) -> list[dict]:
    """Connected machines with nothing on them right now: no deal, no hold, no task, no open job."""
    t = iso(now())
    out = []
    for m in con.execute("SELECT * FROM machines ORDER BY id").fetchall():
        m = dict(m)
        if not is_up(m) or not m["agent_token"]:      # a spreadsheet machine has no agent to run a job
            continue
        if con.execute("SELECT 1 FROM placements WHERE machine_id = ? AND start <= ? AND end > ?", (m["id"], t, t)).fetchone():
            continue
        if con.execute("SELECT 1 FROM jobs WHERE machine_id = ? AND status NOT IN ('stopped', 'failed')", (m["id"],)).fetchone():
            continue
        out.append(m)
    return out


def choose(job: dict, free: list[dict], sp: dict):
    """(machine, model, reason), or (None, None, why it is still waiting)."""
    if job["kind"] == "train":
        if not free:
            return None, None, "Waiting for a free machine."
        cannot = [m for m in free if not jobs.models_of(m)]
        if cannot:
            return cannot[0], None, "A machine that cannot serve a model, so the ones that can stay free for questions."
        known = [(max((ms for (c, _), ms in sp.items() if c == m["chip_id"]), default=0), m) for m in free]
        return max(known, key=lambda x: x[0])[1], None, "The slowest free machine, so faster ones stay free for questions."
    tested = [(m, model, sp[(m["chip_id"], model)]) for m in free for model in jobs.models_of(m)
              if (not job["model_id"] or model == job["model_id"]) and (m["chip_id"], model) in sp]
    if not tested:
        wanted = f" with {job['model_id']}" if job["model_id"] else " with a tested model"
        return None, None, f"Waiting for a free machine{wanted}."
    fit = [c for c in tested if not unfit(c[0], c[1])]
    if not fit:
        return None, None, "Waiting. " + unfit(tested[0][0], tested[0][1])
    target = job["target_ms"]
    ok = [c for c in fit if target is None or c[2] <= target]
    gpu = [c for c in ok if on_gpu(c[0])]
    if gpu and len(gpu) < len(ok):
        m, model, ms = max(gpu, key=lambda c: c[2])
        return m, model, (f"Runs it on the graphics chip, at {ms:.0f} ms a token"
                          + (f" against a limit of {target:.0f}." if target else ".")
                          + (" The slowest such machine, so faster ones stay free." if len(gpu) > 1 else ""))
    if ok:
        m, model, ms = max(ok, key=lambda c: c[2])
        others = len(tested) > 1
        if target is None:
            why = f"The slowest free machine ({ms:.0f} ms a token)" + (", so faster ones stay free." if others else ". It was the only one free.")
        else:
            why = (f"The slowest free machine that is fast enough: {ms:.0f} ms a token against a limit of {target:.0f}."
                   + (" Faster ones stay free." if others else ""))
        return m, model, why
    m, model, ms = min(fit, key=lambda c: c[2])
    return m, model, f"No free machine meets the limit of {target:.0f} ms a token. This is the fastest one free, at {ms:.0f}."


def recommend(con, feel: str = "any") -> list[dict]:
    """Every connected machine for a question: its specs, and whether it would be chosen now or why not. The choice is choose()'s."""
    if feel not in TARGET_MS:
        raise Fail(400, "Choose how fast it must be: any, relaxed, normal or fast.", "bad_feel")
    target, sp, free = TARGET_MS[feel], speeds(con), free_machines(con)
    best, best_model, why = choose({"kind": "answer", "model_id": None, "target_ms": target}, free, sp)
    out = []
    for m in con.execute("SELECT * FROM machines WHERE agent_token IS NOT NULL ORDER BY id").fetchall():
        m = dict(m)
        if not is_up(m):
            continue
        models = sorted((sp[(m["chip_id"], x)], x) for x in jobs.models_of(m) if (m["chip_id"], x) in sp)
        ms, model = models[0] if models else (None, None)
        if best and m["id"] == best["id"]:
            verdict, reason, model, ms = "best", why, best_model, sp[(m["chip_id"], best_model)]
        elif not model:
            verdict, reason = "no", "Has a model, but its speed is not tested yet." if jobs.models_of(m) else "Has no model. It can run training tasks."
        elif m["id"] not in {x["id"] for x in free}:
            verdict, reason = "busy", "Busy with other work right now."
        elif unfit(m, model):
            verdict, reason = "no", unfit(m, model)
        elif target and ms > target:
            verdict, reason = "no", f"Too slow: {ms:.0f} ms a token against a limit of {target:.0f}."
        elif best and on_gpu(best) and not on_gpu(m):
            verdict, reason = "could", "Could do it, but on its processor. A machine with a graphics chip comes first."
        else:
            verdict, reason = "could", "Could do it. Kept free because it is faster than this job needs."
        v = view(m)
        out.append({"id": m["id"], "name": v["name"], "verdict": verdict, "reason": reason, "model_id": model,
                    "tokens_per_s": round(1000 / ms, 1) if ms else None, "needs_gb": needs_gb(model), "free_gb": free_gb(m),
                    "memory_gb": m["memory_gb"], "chip": m["reported_chip"], "via": v["via"], "specs": v["specs"], "live": v["live"]})
    return sorted(out, key=lambda x: (["best", "could", "busy", "no"].index(x["verdict"]), x["id"]))


def place(con) -> int:
    """Gives every waiting job a machine if one is free. Called whenever something may have changed."""
    waiting = con.execute("SELECT * FROM jobs WHERE status = 'waiting' ORDER BY id").fetchall()
    if not waiting:
        return 0
    free, sp, placed = free_machines(con), speeds(con), 0
    for j in waiting:
        skip = set(json.loads(j["tried"] or "[]"))
        m, model, why = choose(dict(j), [x for x in free if x["id"] not in skip], sp)
        if m and any(x == 0 for x in skip):
            why += " Moved here because the machine before it left."
        if not m:
            if not skip:        # a job that a machine already refused keeps the note that says so
                con.execute("UPDATE jobs SET note = ? WHERE id = ?", (why, j["id"]))
            continue
        free = [x for x in free if x["id"] != m["id"]]
        length = (j["seconds"] or 0) + settings.TRAIN_GRACE_S if j["kind"] == "train" else settings.ANSWER_MAX_S
        con.execute("UPDATE jobs SET status = 'queued', machine_id = ?, model_id = COALESCE(?, model_id), reason = ?, note = NULL"
                    " WHERE id = ?", (m["id"], model, why, j["id"]))
        con.execute("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'task', ?, ?, ?)",
                    (m["id"], m["gpus"], j["id"], iso(now()), iso(now() + timedelta(seconds=length))))
        placed += 1
    return placed


def retry(con, job_id: int, left: bool = False) -> bool:
    """A sent job that failed on one machine goes back in line for another, a few times at most. With left, the machine
    went away in the middle: it may be used again if it comes back, so it counts as a try but is not ruled out."""
    j = con.execute("SELECT * FROM jobs WHERE id = ?", (job_id,)).fetchone()
    if not j or j["deal_id"] is not None or j["rental_id"] is not None or j["kind"] not in ("answer", "train") or j["status"] != "failed" or j["stop_state"]:
        return False
    tried = json.loads(j["tried"] or "[]") + [0 if left else j["machine_id"]]          # no machine has id 0
    if len(tried) >= settings.SEND_MAX_TRIES:
        return False
    name = con.execute("SELECT reported_name n FROM machines WHERE id = ?", (j["machine_id"],)).fetchone()
    con.execute("DELETE FROM placements WHERE kind = 'task' AND ref_id = ?", (job_id,))     # it holds no machine while it waits
    con.execute("UPDATE jobs SET status = 'waiting', machine_id = NULL, reason = NULL, stop_state = 0, steps_per_s = NULL, tokens_per_s = NULL,"
                " model_id = CASE WHEN any_model = 1 THEN NULL ELSE model_id END, stopped_at = NULL, tried = ?, note = ? WHERE id = ?",
                (json.dumps(tried), f"{name['n'] if name else 'A machine'} {'left in the middle' if left else 'could not run it'}. Waiting for another machine.", job_id))
    return True


def recent(con, limit: int = 60) -> list[dict]:
    out = []
    for r in con.execute("SELECT j.*, m.reported_name machine, m.via FROM jobs j LEFT JOIN machines m ON m.id = j.machine_id"
                         " WHERE j.kind IN ('answer', 'train') AND j.deal_id IS NULL AND j.rental_id IS NULL ORDER BY j.id DESC LIMIT ?", (limit,)):
        out.append({"id": r["id"], "kind": r["kind"], "status": r["status"], "machine": r["machine"], "via": r["via"],
                    "model_id": r["model_id"], "prompt": r["prompt"], "seconds": r["seconds"], "target_ms": r["target_ms"],
                    "reason": r["reason"], "note": r["note"], "reply": r["reply"], "tokens_per_s": r["tokens_per_s"],
                    "steps_per_s": r["steps_per_s"], "created_at": r["created_at"], "started_at": r["started_at"],
                    "stopped_at": r["stopped_at"]})
    return out
