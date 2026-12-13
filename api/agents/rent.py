"""Renting a computer: say what to run, and the best free machine for it is taken, for a few minutes.

Quoted rentals recheck the offer before starting and keep the same rate, model and agent for the session.
Only legacy, unquoted rentals use best() and automatically retry on another machine after a failure.
A rental ends when it is returned, when its time is up, or after a few minutes with nothing running.

A job here is the same as any other: a question for a model the machine already has, or the built-in training task.
"""
import json
import secrets
from contextlib import closing
from datetime import timedelta

from fastapi import APIRouter, Depends, Header

from .. import db, settings
from ..common import Fail, desk, iso, now, parse
from . import dispatch, jobs, offer
from .registry import is_up, view

router = APIRouter()
KINDS = ("answer", "train")


def renter(x_desk_passcode: str | None = Header(None)) -> None:
    """Anyone when the site is open for renting, otherwise only the desk."""
    if not settings.OPEN_RENT:
        desk(x_desk_passcode)


def best(con, kind: str, skip: set[int] = frozenset()):
    """(machine, model, reason) for the strongest free machine for this job, or (None, None, why not)."""
    free = [m for m in dispatch.free_machines(con) if m["id"] not in skip]
    if kind == "answer":
        sp = dispatch.speeds(con)
        tested = [(m, model, sp[(m["chip_id"], model)]) for m in free for model in jobs.models_of(m) if (m["chip_id"], model) in sp]
        fit = [c for c in tested if not dispatch.unfit(c[0], c[1])]
        if not fit:
            return None, None, "No computer with a tested model is free right now. Try again in a moment."
        m, model, ms = min(fit, key=lambda c: (c[2], c[0]["id"]))
        room = dispatch.free_gb(m)
        why = f"The fastest free computer for this: {1000 / ms:.0f} tokens a second in its own test"
        why += f", with {room} GB of memory free." if room is not None else "."
        return m, model, why
    fit = [m for m in free if not dispatch.unfit(m, None)]
    if not fit:
        return None, None, "No computer is free right now. Try again in a moment."

    def strength(m):
        last = con.execute("SELECT steps_per_s, note FROM jobs WHERE machine_id = ? AND kind = 'train' AND status = 'stopped'"
                           " AND steps_per_s IS NOT NULL ORDER BY id DESC LIMIT 1", (m["id"],)).fetchone()
        on_gpu = bool(last and "on the graphics chip" in (last["note"] or ""))
        # A browser trains on its graphics chip when it can; its speed is not comparable with the processor's.
        return (on_gpu or (m["via"] == "browser" and dispatch.on_gpu(m)), last["steps_per_s"] if last else 0, -m["id"])
    m = max(fit, key=strength)
    gpu, speed, _ = strength(m)
    why = ("It trains on its graphics chip" if gpu else "The fastest free computer for training" if speed else "It is free now")
    return m, None, why + (f": {speed:,.0f} steps a second last time." if speed else ". It has not trained before, so its speed is not known yet.")


def take(con, rental_id: int, m: dict, ends_at: str) -> None:
    con.execute("DELETE FROM placements WHERE kind = 'rental' AND ref_id = ?", (rental_id,))
    con.execute("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'rental', ?, ?, ?)",
                (m["id"], m["gpus"], rental_id, iso(now()), ends_at))


def add_job(con, r, body: dict) -> int:
    kind = body.get("kind")
    if kind not in KINDS:
        raise Fail(400, "Choose a job: a question for a model, or a training run.", "bad_kind")
    if r["quote"] and kind != r["kind"]:
        raise Fail(409, "Return this machine and get a new quote to change tasks.", "quote_kind")
    if con.execute("SELECT 1 FROM jobs WHERE rental_id = ? AND status NOT IN ('stopped', 'failed')", (r["id"],)).fetchone():
        raise Fail(409, "This computer is still running your last job.", "busy")
    prompt = seconds = None
    m = dict(con.execute("SELECT * FROM machines WHERE id = ?", (r["machine_id"],)).fetchone())
    model = "built-in training task"
    if kind == "answer":
        prompt = body.get("prompt")
        prompt = prompt.strip()[:2000] if isinstance(prompt, str) else ""
        if not prompt:
            raise Fail(400, "Type something for the model first.", "no_prompt")
        if r["quote"]:
            model = json.loads(r["quote"])["model_id"]
            if model not in jobs.models_of(m) or body.get("model_id", model) != model:
                raise Fail(409, "Return this machine and get a new quote to change models.", "quote_model")
        else:
            sp = dispatch.speeds(con)
            have = sorted((sp[(m["chip_id"], x)], x) for x in jobs.models_of(m) if (m["chip_id"], x) in sp)
            if not have:
                raise Fail(409, "This computer can train but has no model to answer with. Return it and rent one for questions.", "no_model")
            model = have[0][1]
    else:
        seconds = body.get("seconds")
        if not isinstance(seconds, int) or isinstance(seconds, bool) or not 5 <= seconds <= settings.RENT_TRAIN_MAX_S:
            raise Fail(400, f"Choose how long to train, from 5 to {settings.RENT_TRAIN_MAX_S} seconds.", "bad_seconds")
        if r["quote"] and iso(now() + timedelta(seconds=seconds)) > r["ends_at"]:
            raise Fail(409, "There is too little time left for this run. Get a new quote.", "time_left")
    return con.execute("INSERT INTO jobs (rental_id, machine_id, model_id, kind, prompt, seconds, status, created_at)"
                       " VALUES (?, ?, ?, ?, ?, ?, 'queued', ?)", (r["id"], m["id"], model, kind, prompt, seconds, iso(now()))).lastrowid


def finish(con, r, why: str) -> None:
    """Gives the computer back. The receipt ends at the deadline even if the next poll comes late."""
    ended_at = iso(now())
    if r["quote"]:
        ended_at = min(ended_at, r["ends_at"])
        last = con.execute("SELECT status, stopped_at FROM jobs WHERE rental_id = ? ORDER BY id DESC LIMIT 1",
                           (r["id"],)).fetchone()
        if last and last["status"] == "stopped" and last["stopped_at"]:
            idle_at = iso(parse(last["stopped_at"]) + timedelta(seconds=settings.RENT_IDLE_S))
            ended_at = min(ended_at, idle_at)
    for j in con.execute("SELECT * FROM jobs WHERE rental_id = ? AND status NOT IN ('stopped', 'failed')", (r["id"],)).fetchall():
        if j["status"] != "queued" and j["kind"] == "train":
            con.execute("UPDATE jobs SET stop_state = 1 WHERE id = ? AND stop_state = 0", (j["id"],))
        else:
            status = "failed" if r["quote"] else "stopped"
            con.execute("UPDATE jobs SET status = ?, stopped_at = ?, note = ? WHERE id = ?", (status, iso(now()), why, j["id"]))
    con.execute("DELETE FROM placements WHERE kind = 'rental' AND ref_id = ?", (r["id"],))
    con.execute("UPDATE rentals SET ended_at = ?, note = ? WHERE id = ?", (ended_at, why, r["id"]))


def settle(con) -> None:
    """Keeps every open rental true. Call after jobs.sweep, which fails the jobs of a machine that went away."""
    for r in con.execute("SELECT * FROM rentals WHERE ended_at IS NULL").fetchall():
        if iso(now()) >= r["ends_at"]:
            finish(con, r, "Your time is up.")
            continue
        m = con.execute("SELECT * FROM machines WHERE id = ?", (r["machine_id"],)).fetchone()
        j = con.execute("SELECT * FROM jobs WHERE rental_id = ? ORDER BY id DESC LIMIT 1", (r["id"],)).fetchone()
        gone, broke = not is_up(dict(m)), bool(j and j["status"] == "failed")
        # A machine ID can be reused when another machine joins with the same name.
        if r["quote"] and (gone or broke or not offer.same_registration(m, json.loads(r["quote"]))):
            problem = "The job failed." if broke and not gone else "The machine disconnected."
            finish(con, r, problem + " Get a new quote to try again.")
            continue
        if gone or broke:
            tried = json.loads(r["tried"] or "[]") + [m["id"]]
            kind = j["kind"] if j else r["kind"]
            new, model, why = best(con, kind, set(tried)) if len(tried) <= settings.SEND_MAX_TRIES else (None, None, "")
            if new:
                con.execute("UPDATE rentals SET machine_id = ?, reason = ?, tried = ?, note = ? WHERE id = ?",
                            (new["id"], why, json.dumps(tried),
                             f"{m['reported_name']} {'left' if gone else 'could not run it'}, so you were moved to the next best one.", r["id"]))
                take(con, r["id"], new, r["ends_at"])
                if broke:
                    con.execute("UPDATE jobs SET machine_id = ?, model_id = COALESCE(?, model_id), status = 'queued', stop_state = 0,"
                                " note = NULL, stopped_at = NULL WHERE id = ?", (new["id"], model, j["id"]))
            elif gone:
                finish(con, r, f"{m['reported_name']} left, and no other computer is free.")
            continue
        if j is None or j["status"] == "stopped":
            quiet_since = parse((j["stopped_at"] if j else None) or r["started_at"])
            if now() - quiet_since > timedelta(seconds=settings.RENT_IDLE_S):
                finish(con, r, "Returned because nothing was running.")


def find(con, token: str):
    r = con.execute("SELECT * FROM rentals WHERE token = ?", (token,)).fetchone()
    if not r:
        raise Fail(404, "There is no such rental.", "no_rental")
    return r


def show(con, token: str) -> dict:
    r = find(con, token)
    v = view(dict(con.execute("SELECT * FROM machines WHERE id = ?", (r["machine_id"],)).fetchone()))
    if r["quote"] and r["ended_at"]:    # a previous renter cannot watch the next renter's work
        v.update(live={}, running=None)
    return {"token": r["token"], "reason": r["reason"], "note": r["note"], "started_at": r["started_at"], "ends_at": r["ends_at"],
            "ended": r["ended_at"] is not None, "ended_at": r["ended_at"],
            "quote": json.loads(r["quote"]) if r["quote"] else None,
            "machine": {k: v[k] for k in ("name", "chip", "os", "memory_gb", "via", "up", "running", "specs", "live")},
            "jobs": [{**jobs.view(dict(j)), "prompt": j["prompt"], "reply": j["reply"]} for j in con.execute(
                "SELECT * FROM jobs WHERE rental_id = ? ORDER BY id DESC", (r["id"],))]}


@router.post("/rent/quote", dependencies=[Depends(renter)])
def quote(body: dict):
    """Read one consistent snapshot without holding a machine or submitting a prompt."""
    with closing(db.connect()) as con:
        con.execute("BEGIN")
        return offer.preview(con, body)


@router.post("/rent/start", dependencies=[Depends(renter)])
def start(body: dict):
    """A client using quotes must never start an unquoted job, even against an older server."""
    if "quote" not in body:
        raise Fail(400, "Get a quote before renting this machine.", "bad_quote")
    return rent(body)


@router.post("/rent", dependencies=[Depends(renter)])
def rent(body: dict):
    """Recheck availability, take the machine and queue the job in the same write transaction."""
    if body.get("kind") not in KINDS:
        raise Fail(400, "Choose a job: a question for a model, or a training run.", "bad_kind")
    from ..capacity.routes import expire
    with db.transaction() as con:
        expire(con)
        settle(con)
        started = now()
        ends = iso(started + timedelta(minutes=settings.RENT_MINUTES))
        terms = None
        if "quote" in body:
            m, _, why, terms = offer.reserve(con, body, ends_at=ends)
        else:
            m, _, why = best(con, body["kind"])
            if not m:
                raise Fail(409, why, "none_free")
        token = secrets.token_urlsafe(16)
        rid = con.execute("INSERT INTO rentals (token, machine_id, kind, reason, started_at, ends_at, quote)"
                          " VALUES (?, ?, ?, ?, ?, ?, ?)",
                          (token, m["id"], body["kind"], why, iso(started), ends, json.dumps(terms) if terms else None)).lastrowid
        take(con, rid, m, ends)
        add_job(con, find(con, token), body)
        return show(con, token)


@router.get("/rent/{token}")
def rental(token: str):
    with db.transaction() as con:
        jobs.sweep(con)
        settle(con)
        return show(con, token)


@router.post("/rent/{token}/jobs")
def another(token: str, body: dict):
    with db.transaction() as con:
        jobs.sweep(con)
        settle(con)
        r = find(con, token)
        if not r["ended_at"]:
            add_job(con, r, body)
            return show(con, token)
    # Commit any release in settle() before reporting the expired lease.
    raise Fail(409, "This rental has ended. Rent again to run more.", "ended")


@router.post("/rent/{token}/return")
def give_back(token: str):
    with db.transaction() as con:
        r = find(con, token)
        if not r["ended_at"]:
            finish(con, r, "You returned it.")
        dispatch.place(con)
        return show(con, token)
