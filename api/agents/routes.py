"""Real machines: register, heartbeat, jobs. The server never connects to a machine; agents call in."""
import re
import json
import secrets
from datetime import timedelta

from fastapi import APIRouter, Depends, Header

from .. import db, settings
from ..common import Fail, desk, iso, now, viewer
from . import dispatch, jobs, rent
from .registry import clean_live, clean_specs, is_up, view

router = APIRouter()
STATUSES = {"idle", "testing", "loading", "running", "training", "leaving"}


def agent(x_agent_token: str | None = Header(None)) -> dict:
    con = db.connect()
    m = con.execute("SELECT * FROM machines WHERE agent_token = ?", (x_agent_token or "",)).fetchone()
    con.close()
    if not m:
        raise Fail(401, "This machine is not registered. Register again.", "bad_agent")
    return dict(m)


@router.post("/agents/register")
def register(body: dict, x_agent_token: str | None = Header(None)):
    if settings.JOIN_CODE and not secrets.compare_digest(str(body.get("join_code") or ""), settings.JOIN_CODE):
        raise Fail(403, "That join code is not right. Ask the team for the current one.", "bad_join_code")
    name = str(body.get("name") or "").strip()
    if not name:
        raise Fail(400, "The machine needs a name.", "no_name")
    if len(name) > 40 or re.search(r"curl |https?://|\||irm |iex", name, re.I):     # the join line pasted where the name goes
        raise Fail(400, "That looks like a command, not a name. Give the machine a short name, such as Maya's machine.", "bad_name")
    via = "browser" if body.get("via") == "browser" else "agent"
    mem = body.get("memory_gb")
    fields = (secrets.token_urlsafe(24), body.get("chip"), body.get("os"),
              float(mem) if isinstance(mem, (int, float)) else None, int(bool(body.get("has_nvidia"))),
              json.dumps([str(x) for x in body.get("models_available") or []]), iso(now()),
              clean_specs(body.get("specs")))
    with db.transaction() as con:
        old = con.execute("SELECT id, agent_token FROM machines WHERE reported_name = ? AND agent_token IS NOT NULL", (name,)).fetchone()
        if old:      # the same machine coming back keeps its row, its measurements and its deals
            mid = old["id"]
            # A browser tests itself before registering its loaded model. Only a
            # tab presenting its current token can carry those tests forward.
            if not secrets.compare_digest(old["agent_token"], x_agent_token or ""):
                con.execute("UPDATE machines SET test_after_id = (SELECT COALESCE(MAX(id), 0) FROM measurements)"
                            " WHERE id = ?", (mid,))
            con.execute("UPDATE machines SET agent_token=?, reported_chip=?, reported_os=?, memory_gb=?, has_nvidia=?,"
                        " models_available=?, last_seen=?, specs=?, live=NULL, tokens_per_s=NULL, status='up', agent_status='idle', via=? WHERE id=?", (*fields, via, mid))
            jobs.restarted(con, mid)      # whatever it had loaded is gone
        else:
            mid = con.execute("INSERT INTO machines (gpus, status, reported_name, agent_token, reported_chip, reported_os,"
                              " memory_gb, has_nvidia, models_available, last_seen, specs, agent_status, via)"
                              " VALUES (1, 'up', ?, ?, ?, ?, ?, ?, ?, ?, ?, 'idle', ?)", (name, *fields, via)).lastrowid
            con.execute("UPDATE machines SET chip_id = ? WHERE id = ?", (f"m{mid}", mid))   # each machine is its own type
    return {"machine_id": mid, "agent_token": fields[0]}


@router.post("/agents/heartbeat")
def heartbeat(body: dict, m: dict = Depends(agent)):
    status = body.get("status")
    if status not in STATUSES:
        raise Fail(400, "That status is not one the server knows.", "bad_status")
    tps = body.get("tokens_per_s")
    con = db.connect()
    con.execute("UPDATE machines SET last_seen=?, status=?, agent_status=?, tokens_per_s=?, live=? WHERE id=?",
                (iso(now()), "down" if status == "leaving" else "up", status,
                 float(tps) if isinstance(tps, (int, float)) else None, clean_live(body.get("live")), m["id"]))
    con.close()
    return {"ok": True}


@router.get("/agents/jobs/next")
def next_job(m: dict = Depends(agent)):
    with db.transaction() as con:      # the write lock makes sure a job is handed out once
        jobs.sweep(con)
        rent.settle(con)
        dispatch.place(con)            # a machine asking for work is the moment to hand out what is waiting
        return {"job": jobs.next_for(con, m["id"])}


@router.post("/agents/jobs/{job_id}/status")
def job_status(job_id: int, body: dict, m: dict = Depends(agent)):
    if body.get("status") not in jobs.AGENT_STATUSES:
        raise Fail(400, "That job status is not one the server knows.", "bad_status")
    with db.transaction() as con:
        if not jobs.report(con, m["id"], job_id, body):
            raise Fail(404, "There is no such job.", "no_job")
        if body.get("status") == "failed":
            dispatch.retry(con, job_id)    # a sent job that one machine could not run is tried on another
        dispatch.place(con)            # a machine that just finished can take the next job in line
    return {"ok": True}


@router.get("/join-info", dependencies=[Depends(desk)])
def join_info():
    """What the desk needs to make a join link. The code is only ever shown to the desk."""
    return {"join_code": settings.JOIN_CODE}


@router.get("/machines", dependencies=[Depends(viewer)])
def machines():
    con = db.connect()
    counts = {r["chip_id"]: r["n"] for r in con.execute("SELECT chip_id, COUNT(*) n FROM measurements WHERE ms_per_token IS NOT NULL GROUP BY chip_id")}
    tested = {}       # {machine's chip id: {model: tokens a second}} from its own latest speed test, short request
    for r in con.execute("SELECT chip_id, model_id, ms_per_token FROM measurements WHERE source = 'measured' AND ms_per_token > 0"
                         " AND source_note LIKE '%short request%' ORDER BY id"):
        tested.setdefault(r["chip_id"], {})[r["model_id"]] = round(1000 / r["ms_per_token"], 1)
    jobs.sweep(con)
    out = []
    for m in con.execute("SELECT m.*, s.name site_name FROM machines m LEFT JOIN sites s ON s.id = m.site_id"
                         " ORDER BY m.id").fetchall():
        v = view(dict(m), counts.get(m["chip_id"], 0))
        v["jobs"] = [jobs.view(dict(j)) for j in con.execute(
            "SELECT * FROM jobs WHERE machine_id = ? AND kind IN ('serve', 'train', 'answer') AND status NOT IN ('stopped', 'failed')"
            " ORDER BY id", (m["id"],))]
        last = con.execute("SELECT * FROM jobs WHERE machine_id = ? AND kind = 'train' AND status IN ('stopped', 'failed')"
                           " ORDER BY id DESC LIMIT 1", (m["id"],)).fetchone()
        v["tested"] = tested.get(m["chip_id"], {})
        v["last_training"] = jobs.view(dict(last)) if last else None
        out.append(v)
    con.close()
    return {"last_updated": iso(now()), "machines": out}


@router.put("/machines/{machine_id}/price", dependencies=[Depends(desk)])
def set_price(machine_id: int, body: dict):
    """The operator's own price per hour for one machine (C44). Empty clears it. Never filled in by the server."""
    price = body.get("price_per_hour")
    if price is not None and (not isinstance(price, (int, float)) or isinstance(price, bool) or not 0 <= price <= 10000):
        raise Fail(400, "Type a price per hour in dollars, from 0 to 10000, or leave it empty.", "bad_price")
    with db.transaction() as con:
        if not con.execute("UPDATE machines SET operator_price_per_hour = ? WHERE id = ?", (price, machine_id)).rowcount:
            raise Fail(404, "There is no such machine.", "no_machine")
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', 'price', ?, ?)",
                    (f"machine {machine_id}: {price}", iso(now())))
    return {"ok": True, "price_per_hour": price}


@router.delete("/machines/{machine_id}", dependencies=[Depends(desk)])
def remove_machine(machine_id: int):
    """Takes a machine that has gone away off the board. Refused while it is connected or a deal still names it."""
    with db.transaction() as con:
        m = con.execute("SELECT * FROM machines WHERE id = ?", (machine_id,)).fetchone()
        if not m:
            raise Fail(404, "There is no such machine.", "no_machine")
        if m["agent_token"] and is_up(dict(m)):
            raise Fail(409, "This machine is still connected. Stop it first, then remove it.", "still_connected")
        if con.execute("SELECT 1 FROM deals WHERE chip_id = ?", (m["chip_id"],)).fetchone():
            raise Fail(409, "A deal still names this machine. Remove its deals first.", "has_deals")
        con.execute("DELETE FROM placements WHERE machine_id = ?", (machine_id,))
        con.execute("DELETE FROM jobs WHERE machine_id = ?", (machine_id,))
        if m["chip_id"] == f"m{machine_id}":          # a joined machine is its own type; a spreadsheet machine shares a published one
            con.execute("DELETE FROM measurements WHERE chip_id = ?", (m["chip_id"],))
            con.execute("DELETE FROM allocations WHERE chip_id = ?", (m["chip_id"],))
        con.execute("DELETE FROM machines WHERE id = ?", (machine_id,))
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', 'remove', ?, ?)", (f"machine {machine_id}", iso(now())))
    return {"ok": True}


@router.post("/machines/{machine_id}/train", dependencies=[Depends(desk)])
def train(machine_id: int, body: dict):
    """Starts the built-in training task on one machine. The server chooses when and for how long, never what runs."""
    from ..capacity.routes import clock, expire, label
    seconds = body.get("seconds")
    if not isinstance(seconds, int) or not 5 <= seconds <= settings.TRAIN_MAX_S:
        raise Fail(400, f"Choose how long to train, from 5 to {settings.TRAIN_MAX_S} seconds.", "bad_seconds")
    with db.transaction() as con:
        expire(con)
        jobs.sweep(con)
        m = con.execute("SELECT * FROM machines WHERE id = ?", (machine_id,)).fetchone()
        if not m:
            raise Fail(404, "There is no such machine.", "no_machine")
        m = dict(m)
        if not is_up(m):
            raise Fail(409, f"{label(m)} is not connected right now.", "down")
        end = iso(now() + timedelta(seconds=seconds))
        busy = con.execute("SELECT MIN(end) e FROM placements WHERE machine_id = ? AND start < ? AND end > ?",
                           (machine_id, end, iso(now()))).fetchone()["e"]
        if busy:
            raise Fail(409, f"{label(m)} is taken until {clock(busy)}. Stop or release what it is doing first.", "busy",
                       earliest=busy)
        job = jobs.start_training(con, m, seconds)
    return {"job_id": job, "status": "queued"}


@router.post("/machines/{machine_id}/stop", dependencies=[Depends(desk)])
def stop(machine_id: int):
    with db.transaction() as con:
        n = jobs.stop_tasks(con, machine_id, "stopped from the desk")
    if not n:
        raise Fail(409, "That machine has no training task to stop.", "nothing_running")
    return {"ok": True}


@router.post("/jobs", dependencies=[Depends(desk)])
def send_jobs(body: dict):
    """Sends one or more jobs to the data center. The dispatcher chooses the machine for each."""
    from ..capacity.routes import expire
    with db.transaction() as con:
        expire(con)
        jobs.sweep(con)
        ids = dispatch.send(con, body)
    return {"job_ids": ids}


@router.get("/recommend", dependencies=[Depends(viewer)])
def recommend(feel: str = "any"):
    """Which machine a question would go to now, and why not the others. Sends nothing."""
    con = db.connect()
    try:
        return {"last_updated": iso(now()), "machines": dispatch.recommend(con, feel)}
    finally:
        con.close()


@router.get("/jobs", dependencies=[Depends(viewer)])
def list_jobs():
    with db.transaction() as con:
        jobs.sweep(con)
        dispatch.place(con)
        out = dispatch.recent(con)
    return {"last_updated": iso(now()), "jobs": out}
