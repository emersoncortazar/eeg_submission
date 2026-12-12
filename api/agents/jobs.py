"""The job queue for real machines (Sacha's area).

A job only ever names a model from the machine's own list. The agent never runs anything the server sends.

Kinds the agent knows (tools/agent.py):
  serve  {"id", "kind": "serve", "model_id"}             load the model and keep it loaded for a deal
  try    {"id", "kind": "try", "model_id", "prompt"}     ask the loaded model one question
  stop   {"id": <the serve job's id>, "kind": "stop"}    unload; the agent reports "stopped" on the serve job

Job statuses: queued (waiting to be handed out), sent, loading, running, stopped, failed.
A serve job's stop_state: 0 no stop, 1 stop waiting to be handed out, 2 stop handed out.
Every job and every stop is handed out once.
"""
import json
import time

from .. import settings
from ..common import iso, now
from .registry import is_up

DONE = ("stopped", "failed")
AGENT_STATUSES = {"loading", "running", "stopped", "failed"}


def machine_for_deal(con, deal_id: int) -> dict | None:
    r = con.execute("SELECT m.* FROM placements p JOIN machines m ON m.id = p.machine_id WHERE p.ref_id = ?"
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


def sweep(con) -> None:
    """Jobs on a machine that went quiet fail; deals whose time is over stop serving."""
    for j in con.execute("SELECT j.id, m.* FROM jobs j JOIN machines m ON m.id = j.machine_id"
                         " WHERE j.status NOT IN ('stopped', 'failed')").fetchall():
        m = dict(j)
        if not is_up(m):
            con.execute("UPDATE jobs SET status = 'failed', stopped_at = ?, note = 'machine went offline' WHERE id = ?",
                        (iso(now()), j[0]))
    ended = con.execute("SELECT DISTINCT j.deal_id FROM jobs j JOIN placements p ON p.ref_id = j.deal_id"
                        " WHERE j.kind = 'serve' AND j.status NOT IN ('stopped', 'failed') AND p.end <= ?",
                        (iso(now()),)).fetchall()
    for r in ended:
        stop_serving(con, r["deal_id"], "the deal's time is over")


def next_for(con, machine_id: int) -> dict | None:
    """Stops first, then questions, then new models to load. Each is handed out once."""
    j = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind = 'serve' AND stop_state = 1"
                    " AND status NOT IN ('stopped', 'failed') ORDER BY id LIMIT 1", (machine_id,)).fetchone()
    if j:
        con.execute("UPDATE jobs SET stop_state = 2 WHERE id = ?", (j["id"],))
        return {"id": j["id"], "kind": "stop"}
    for kind in ("try", "serve"):
        j = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind = ? AND status = 'queued' ORDER BY id LIMIT 1",
                        (machine_id, kind)).fetchone()
        if j:
            con.execute("UPDATE jobs SET status = 'sent', started_at = ? WHERE id = ?", (iso(now()), j["id"]))
            out = {"id": j["id"], "kind": kind, "model_id": j["model_id"]}
            if kind == "try":
                out["prompt"] = j["prompt"]
            return out
    return None


def report(con, machine_id: int, job_id: int, body: dict) -> bool:
    j = con.execute("SELECT * FROM jobs WHERE id = ? AND machine_id = ?", (job_id, machine_id)).fetchone()
    if not j:
        return False
    status, tps = body.get("status"), body.get("tokens_per_s")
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
            "started_at": j["started_at"], "stopped_at": j["stopped_at"], "note": j["note"]}
