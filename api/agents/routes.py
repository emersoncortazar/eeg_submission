"""Real machines: register, heartbeat, jobs. The server never connects to a machine; agents call in."""
import json
import secrets

from fastapi import APIRouter, Depends, Header

from .. import db, settings
from ..common import Fail, desk, iso, now
from . import jobs
from .registry import view

router = APIRouter()
STATUSES = {"idle", "testing", "loading", "running", "leaving"}


def agent(x_agent_token: str | None = Header(None)) -> dict:
    con = db.connect()
    m = con.execute("SELECT * FROM machines WHERE agent_token = ?", (x_agent_token or "",)).fetchone()
    con.close()
    if not m:
        raise Fail(401, "This machine is not registered. Register again.", "bad_agent")
    return dict(m)


@router.post("/agents/register")
def register(body: dict):
    if settings.JOIN_CODE and not secrets.compare_digest(str(body.get("join_code") or ""), settings.JOIN_CODE):
        raise Fail(403, "That join code is not right. Ask the team for the current one.", "bad_join_code")
    name = str(body.get("name") or "").strip()
    if not name:
        raise Fail(400, "The machine needs a name.", "no_name")
    via = "browser" if body.get("via") == "browser" else "agent"
    mem = body.get("memory_gb")
    fields = (secrets.token_urlsafe(24), body.get("chip"), body.get("os"),
              float(mem) if isinstance(mem, (int, float)) else None, int(bool(body.get("has_nvidia"))),
              json.dumps([str(x) for x in body.get("models_available") or []]), iso(now()))
    with db.transaction() as con:
        old = con.execute("SELECT id FROM machines WHERE reported_name = ? AND agent_token IS NOT NULL", (name,)).fetchone()
        if old:      # the same machine coming back keeps its row, its measurements and its deals
            mid = old["id"]
            con.execute("UPDATE machines SET agent_token=?, reported_chip=?, reported_os=?, memory_gb=?, has_nvidia=?,"
                        " models_available=?, last_seen=?, status='up', agent_status='idle', via=? WHERE id=?", (*fields, via, mid))
        else:
            mid = con.execute("INSERT INTO machines (gpus, status, reported_name, agent_token, reported_chip, reported_os,"
                              " memory_gb, has_nvidia, models_available, last_seen, agent_status, via)"
                              " VALUES (1, 'up', ?, ?, ?, ?, ?, ?, ?, ?, 'idle', ?)", (name, *fields, via)).lastrowid
            con.execute("UPDATE machines SET chip_id = ? WHERE id = ?", (f"m{mid}", mid))   # each machine is its own type
    return {"machine_id": mid, "agent_token": fields[0]}


@router.post("/agents/heartbeat")
def heartbeat(body: dict, m: dict = Depends(agent)):
    status = body.get("status")
    if status not in STATUSES:
        raise Fail(400, "That status is not one the server knows.", "bad_status")
    tps = body.get("tokens_per_s")
    con = db.connect()
    con.execute("UPDATE machines SET last_seen=?, status=?, agent_status=?, tokens_per_s=? WHERE id=?",
                (iso(now()), "down" if status == "leaving" else "up", status,
                 float(tps) if isinstance(tps, (int, float)) else None, m["id"]))
    con.close()
    return {"ok": True}


@router.get("/agents/jobs/next")
def next_job(m: dict = Depends(agent)):
    with db.transaction() as con:      # the write lock makes sure a job is handed out once
        return {"job": jobs.next_for(con, m["id"])}


@router.post("/agents/jobs/{job_id}/status")
def job_status(job_id: int, body: dict, m: dict = Depends(agent)):
    if body.get("status") not in jobs.AGENT_STATUSES:
        raise Fail(400, "That job status is not one the server knows.", "bad_status")
    with db.transaction() as con:
        if not jobs.report(con, m["id"], job_id, body):
            raise Fail(404, "There is no such job.", "no_job")
    return {"ok": True}


@router.get("/join-info", dependencies=[Depends(desk)])
def join_info():
    """What the desk needs to make a join link. The code is only ever shown to the desk."""
    return {"join_code": settings.JOIN_CODE}


@router.get("/machines", dependencies=[Depends(desk)])
def machines():
    con = db.connect()
    counts = {r["chip_id"]: r["n"] for r in con.execute("SELECT chip_id, COUNT(*) n FROM measurements GROUP BY chip_id")}
    jobs.sweep(con)
    out = []
    for m in con.execute("SELECT * FROM machines ORDER BY id").fetchall():
        v = view(dict(m), counts.get(m["chip_id"], 0))
        v["jobs"] = [jobs.view(dict(j)) for j in con.execute(
            "SELECT * FROM jobs WHERE machine_id = ? AND kind = 'serve' AND status NOT IN ('stopped', 'failed')"
            " ORDER BY id", (m["id"],))]
        out.append(v)
    con.close()
    return {"last_updated": iso(now()), "machines": out}
