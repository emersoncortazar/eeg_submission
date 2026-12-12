"""The job queue for real machines (Sacha's area).

A job only ever names a model from the machine's own list. The agent never runs anything the server sends.

Kinds the agent knows (tools/agent.py):
  serve  {"id", "kind": "serve", "model_id"}             load the model and keep it loaded for a deal
  try    {"id", "kind": "try", "model_id", "prompt"}     ask the loaded model one question
  stop   {"id": <the job's id>, "kind": "stop"}          unload or stop; the agent reports "stopped" on that job
  train  {"id", "kind": "train", "seconds"}              run the training task built into the agent or the join page
  answer {"id", "kind": "answer", "model_id", "prompt"}  answer one question with a model the machine already has

answer and train jobs can also be sent to the dispatcher (dispatch.py), which chooses the machine. Until a machine
is chosen such a job has status 'waiting' and no machine.

A train job has no deal. It is started from the desk on one machine, and it takes that machine
(a placement of kind 'task') until it reports back.

Job statuses: queued (waiting to be handed out), sent, loading, running, stopped, failed.
A serve job's stop_state: 0 no stop, 1 stop waiting to be handed out, 2 stop handed out.
Every job and every stop is handed out once.
"""
import json
import time
from datetime import timedelta

from .. import settings
from ..common import iso, now
from .registry import is_up

DONE = ("stopped", "failed")
AGENT_STATUSES = {"loading", "running", "stopped", "failed"}


def machine_for_deal(con, deal_id: int) -> dict | None:
    r = con.execute("SELECT m.* FROM placements p JOIN machines m ON m.id = p.machine_id WHERE p.kind = 'hold' AND p.ref_id = ?"
                    " ORDER BY p.id LIMIT 1", (deal_id,)).fetchone()
    return dict(r) if r else None


def models_of(m: dict) -> list[str]:
    return json.loads(m.get("models_available") or "[]")


def start_serving(con, deal: dict) -> int | None:
    """On approval: one serve job when the deal sits on an agent machine and names a model that machine has."""
    m = machine_for_deal(con, deal["id"])
    if not m or not m["agent_token"] or not deal.get("model_id") or deal["model_id"] not in models_of(m):
        return None
    return con.execute("INSERT INTO jobs (deal_id, machine_id, model_id, kind, status, created_at)"
                       " VALUES (?, ?, ?, 'serve', 'queued', ?)",
                       (deal["id"], m["id"], deal["model_id"], iso(now()))).lastrowid


def stop_serving(con, deal_id: int, why: str) -> None:
    """On decline, release or the deal's end. A job never handed out just stops; one the agent has gets a stop."""
    for j in con.execute("SELECT * FROM jobs WHERE deal_id = ? AND kind = 'serve' AND status NOT IN ('stopped', 'failed')",
                         (deal_id,)).fetchall():
        if j["status"] == "queued":
            con.execute("UPDATE jobs SET status = 'stopped', stopped_at = ?, note = ? WHERE id = ?", (iso(now()), why, j["id"]))
        elif j["stop_state"] == 0:
            con.execute("UPDATE jobs SET stop_state = 1, note = ? WHERE id = ?", (why, j["id"]))


def start_training(con, m: dict, seconds: int) -> int:
    """Queues the built-in training task on one machine and takes the machine for that long."""
    jid = con.execute("INSERT INTO jobs (machine_id, model_id, kind, status, created_at, seconds)"
                      " VALUES (?, 'built-in training task', 'train', 'queued', ?, ?)",
                      (m["id"], iso(now()), seconds)).lastrowid
    con.execute("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'task', ?, ?, ?)",
                (m["id"], m["gpus"], jid, iso(now()), iso(now() + timedelta(seconds=seconds + settings.TRAIN_GRACE_S))))
    return jid


def free_task(con, job_id: int) -> None:
    """The machine is free again from now."""
    con.execute("UPDATE placements SET end = ? WHERE kind = 'task' AND ref_id = ? AND end > ?", (iso(now()), job_id, iso(now())))


def stop_tasks(con, machine_id: int, why: str) -> int:
    """Stops whatever training task a machine has. One not yet handed out just stops; a running one gets a stop."""
    n = 0
    for j in con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind = 'train' AND status NOT IN ('stopped', 'failed')",
                         (machine_id,)).fetchall():
        n += 1
        if j["status"] == "queued":
            con.execute("UPDATE jobs SET status = 'stopped', stopped_at = ?, note = ? WHERE id = ?", (iso(now()), why, j["id"]))
            free_task(con, j["id"])
        elif j["stop_state"] == 0:
            con.execute("UPDATE jobs SET stop_state = 1 WHERE id = ?", (j["id"],))
    return n


def restarted(con, machine_id: int) -> int:
    """An agent that registers again has nothing loaded. Its open jobs fail ("machine restarted"), and each
    deal that was being served is queued again, so the model loads back without anyone pressing a button."""
    open_jobs = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND status NOT IN ('stopped', 'failed')",
                            (machine_id,)).fetchall()
    again = []
    for j in open_jobs:
        con.execute("UPDATE jobs SET status = 'failed', stopped_at = ?, note = 'machine restarted' WHERE id = ?",
                    (iso(now()), j["id"]))
        if j["kind"] in ("train", "answer"):
            free_task(con, j["id"])
            hand_over(con, j)
        elif j["kind"] == "serve" and j["stop_state"] == 0 and j["deal_id"] is not None:
            d = con.execute("SELECT d.status FROM deals d JOIN placements p ON p.ref_id = d.id AND p.kind = 'hold'"
                            " WHERE d.id = ? AND p.end > ?", (j["deal_id"], iso(now()))).fetchone()
            if d and d["status"] in ("approved", "signed"):
                again.append(j)
    for j in again:
        con.execute("INSERT INTO jobs (deal_id, machine_id, model_id, kind, status, created_at)"
                    " VALUES (?, ?, ?, 'serve', 'queued', ?)", (j["deal_id"], machine_id, j["model_id"], iso(now())))
    return len(open_jobs)


def hand_over(con, j) -> None:
    """A job the dispatcher placed, on a machine that went away, goes back in line for another machine."""
    if j["reason"]:             # only the dispatcher writes a reason; a task started on one chosen machine stays there
        from . import dispatch
        dispatch.retry(con, j["id"], left=True)


def sweep(con) -> None:
    """Jobs on a machine that went quiet fail; deals whose time is over stop serving."""
    for j in con.execute("SELECT j.id, j.reason job_reason, m.* FROM jobs j JOIN machines m ON m.id = j.machine_id"
                         " WHERE j.status NOT IN ('stopped', 'failed')").fetchall():
        m = dict(j)
        if not is_up(m):
            con.execute("UPDATE jobs SET status = 'failed', stopped_at = ?, note = 'machine went offline' WHERE id = ?",
                        (iso(now()), j[0]))
            free_task(con, j[0])
            hand_over(con, {"id": j[0], "reason": m["job_reason"]})
    late = con.execute("SELECT j.id FROM jobs j JOIN placements p ON p.kind = 'task' AND p.ref_id = j.id"
                       " WHERE j.kind IN ('train', 'answer') AND j.status NOT IN ('stopped', 'failed', 'waiting') AND p.end < ?",
                       (iso(now()),)).fetchall()     # the placement's end already includes the time allowed to report back
    for r in late:      # a task that never reported back
        con.execute("UPDATE jobs SET status = 'failed', stopped_at = ?, note = 'no result in time' WHERE id = ?", (iso(now()), r["id"]))
    ended = con.execute("SELECT DISTINCT j.deal_id FROM jobs j JOIN placements p ON p.kind = 'hold' AND p.ref_id = j.deal_id"
                        " WHERE j.kind = 'serve' AND j.status NOT IN ('stopped', 'failed') AND p.end <= ?",
                        (iso(now()),)).fetchall()
    for r in ended:
        stop_serving(con, r["deal_id"], "the deal's time is over")


def next_for(con, machine_id: int) -> dict | None:
    """Stops first, then questions, then new models to load. Each is handed out once."""
    j = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind IN ('serve', 'train') AND stop_state = 1"
                    " AND status NOT IN ('stopped', 'failed') ORDER BY id LIMIT 1", (machine_id,)).fetchone()
    if j:
        con.execute("UPDATE jobs SET stop_state = 2 WHERE id = ?", (j["id"],))
        return {"id": j["id"], "kind": "stop"}
    for kind in ("try", "answer", "serve", "train"):
        j = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind = ? AND status = 'queued' ORDER BY id LIMIT 1",
                        (machine_id, kind)).fetchone()
        if j:
            con.execute("UPDATE jobs SET status = 'sent', started_at = ? WHERE id = ?", (iso(now()), j["id"]))
            if kind == "train":
                return {"id": j["id"], "kind": "train", "seconds": j["seconds"]}
            out = {"id": j["id"], "kind": kind, "model_id": j["model_id"]}
            if kind in ("try", "answer"):
                out["prompt"] = j["prompt"]
            return out
    return None


def report(con, machine_id: int, job_id: int, body: dict) -> bool:
    j = con.execute("SELECT * FROM jobs WHERE id = ? AND machine_id = ?", (job_id, machine_id)).fetchone()
    if not j:
        return False
    if j["status"] in DONE:
        return True     # already over (time up, returned, given up): a late report must not bring it back to life
    status, tps, sps = body.get("status"), body.get("tokens_per_s"), body.get("steps_per_s")
    if j["kind"] in ("train", "answer"):
        if isinstance(sps, (int, float)):
            con.execute("UPDATE jobs SET steps_per_s = ? WHERE id = ?", (float(sps), job_id))
        if status in DONE:
            free_task(con, job_id)
    con.execute("UPDATE jobs SET status = ?, tokens_per_s = COALESCE(?, tokens_per_s), reply = COALESCE(?, reply),"
                " note = COALESCE(?, note), stopped_at = CASE WHEN ? IN ('stopped', 'failed') THEN ? ELSE stopped_at END"
                " WHERE id = ?",
                (status, float(tps) if isinstance(tps, (int, float)) else None,
                 str(body["reply"]) if body.get("reply") is not None else None,
                 str(body["note"])[:300] if body.get("note") else None, status, iso(now()), job_id))
    return True


def serving_job(con, deal_id: int):
    return con.execute("SELECT * FROM jobs WHERE deal_id = ? AND kind = 'serve' AND status = 'running'"
                       " AND stop_state = 0 ORDER BY id DESC LIMIT 1", (deal_id,)).fetchone()


def ask(connect, deal_id: int, serve: dict, prompt: str) -> dict:
    """Queues one question and waits for the answer, up to TRY_TIMEOUT_S."""
    con = connect()
    jid = con.execute("INSERT INTO jobs (deal_id, machine_id, model_id, kind, prompt, status, created_at)"
                      " VALUES (?, ?, ?, 'try', ?, 'queued', ?)",
                      (deal_id, serve["machine_id"], serve["model_id"], prompt, iso(now()))).lastrowid
    end = time.monotonic() + settings.TRY_TIMEOUT_S
    try:
        while time.monotonic() < end:
            j = con.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone()
            if j["status"] in DONE:
                return dict(j)
            time.sleep(0.25)
        con.execute("UPDATE jobs SET status = 'failed', note = 'no answer in time' WHERE id = ? AND status NOT IN"
                    " ('stopped', 'failed')", (jid,))
        return dict(con.execute("SELECT * FROM jobs WHERE id = ?", (jid,)).fetchone())
    finally:
        con.close()


def view(j: dict) -> dict:
    return {"id": j["id"], "deal_id": j["deal_id"], "machine_id": j["machine_id"], "kind": j["kind"],
            "model_id": j["model_id"], "status": j["status"], "tokens_per_s": j["tokens_per_s"],
            "started_at": j["started_at"], "stopped_at": j["stopped_at"], "note": j["note"],
            "seconds": j["seconds"], "steps_per_s": j["steps_per_s"], "stopping": bool(j["stop_state"])}
