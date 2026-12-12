"""The live update feed (C38): things that change the fleet after it is loaded, each one written down.

Every count is worked out when it is asked for, so after an event the Board, the Plan and every partner's
counts are new on their next refresh. GET /events?since=<id> tells a screen whether anything changed.

Kinds and their payloads:
  machines_arrived   { site, chip, count, gpus_per_machine?, date? }    count is GPUs; no date means from now
  contract_started   { customer, site, chip, count, start, end }       GPUs sold at a site; refused if they do not fit
  contract_ended     { contract_id, date? }                             the GPUs are free from date (default now)
  machine_down       { machine_id }                                     a machine from a spreadsheet or an event
  machine_up         { machine_id }
A machine that joined itself goes down and comes back on its own, from its heartbeats, so it cannot be set here.
"""
import json
from datetime import timedelta

from ..common import Fail, iso, now
from .importer import RowError, day, site_id, text, whole

KINDS = ("machines_arrived", "contract_started", "contract_ended", "machine_down", "machine_up")


def bad(e: RowError):
    raise Fail(400, f"The update was not recorded: {e}.", "bad_event")


def chip(con, v):
    c = text(v, "chip")
    hit = con.execute("SELECT id FROM chips WHERE lower(id) = lower(?)", (c.replace(" ", ""),)).fetchone()
    if not hit:
        raise RowError(f"chip '{c}' is not a chip this tool knows")
    return hit["id"]


def apply(con, kind: str, p: dict) -> dict:
    """Runs inside the caller's write transaction. Returns what the feed shows for this event."""
    from .routes import fit, machines
    if kind not in KINDS:
        raise Fail(400, f"That kind of update is not known. Use one of: {', '.join(KINDS)}.", "bad_kind")
    try:
        if kind == "machines_arrived":
            sid, c = site_id(con, text(p.get("site"), "site")), chip(con, p.get("chip"))
            count, per = whole(p.get("count"), "count", 1), whole(p.get("gpus_per_machine", 8), "gpus_per_machine", 1)
            if per > 16 or count > 100000:
                raise RowError("gpus_per_machine should be 16 or fewer, and count 100000 or fewer")
            when = iso(day(p["date"], "date")) if p.get("date") else None     # no date: counted from now
            left, made = count, 0
            while left > 0:
                con.execute("INSERT INTO machines (site_id, chip_id, gpus, status, available_from, source, via)"
                            " VALUES (?, ?, ?, 'up', ?, 'event', 'import')", (sid, c, min(per, left), when))
                left -= per
                made += 1
            return {"text": f"{count} {c} arrived at {p['site'].strip()}", "machines": made}

        if kind == "contract_started":
            sid, c = site_id(con, text(p.get("site"), "site")), chip(con, p.get("chip"))
            count = whole(p.get("count"), "count", 1)
            s, e = day(p.get("start"), "start"), day(p.get("end"), "end") + timedelta(days=1)
            if e <= s:
                raise RowError("the end date is before the start date")
            ms = [m for m in machines(con, c) if m["site_id"] == sid]
            spots = fit(con, ms, count, 1, iso(s), iso(e))
            if not spots:
                raise Fail(409, f"{count} {c} do not fit at {p['site'].strip()} for those dates. Nothing was recorded.",
                           "not_enough")
            cid = con.execute("INSERT INTO commitments (customer, site_id, chip_id, count, shape, start, end)"
                              " VALUES (?,?,?,?,1,?,?)", (text(p.get("customer"), "customer"), sid, c, count,
                                                          iso(s), iso(e))).lastrowid
            con.executemany("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end)"
                            " VALUES (?, ?, 'commitment', ?, ?, ?)", [(m["id"], n, cid, iso(s), iso(e)) for m, n in spots])
            return {"text": f"A contract for {count} {c} at {p['site'].strip()} started", "contract_id": cid}

        if kind == "contract_ended":
            cid = whole(p.get("contract_id"), "contract_id", 1)
            if not con.execute("SELECT 1 FROM commitments WHERE id = ?", (cid,)).fetchone():
                raise Fail(404, "There is no such contract.", "no_contract")
            when = iso(day(p["date"], "date")) if p.get("date") else iso(now())
            con.execute("UPDATE commitments SET end = MIN(end, ?) WHERE id = ?", (when, cid))
            con.execute("UPDATE placements SET end = MIN(end, ?) WHERE kind = 'commitment' AND ref_id = ?", (when, cid))
            return {"text": f"Contract {cid} ended", "contract_id": cid}

        mid = whole(p.get("machine_id"), "machine_id", 1)
        m = con.execute("SELECT * FROM machines WHERE id = ?", (mid,)).fetchone()
        if not m:
            raise Fail(404, "There is no such machine.", "no_machine")
        if m["agent_token"]:
            raise Fail(409, "That machine joined itself. It goes down and comes back on its own.", "joined_machine")
        con.execute("UPDATE machines SET status = ? WHERE id = ?", ("down" if kind == "machine_down" else "up", mid))
        return {"text": f"Machine {mid} {'went down' if kind == 'machine_down' else 'came back'}", "machine_id": mid}
    except RowError as e:
        bad(e)


def record(con, kind: str, payload: dict, shown: dict) -> int:
    at = iso(now())
    eid = con.execute("INSERT INTO events (kind, payload, at) VALUES (?, ?, ?)",
                      (kind, json.dumps({"input": payload, **shown}), at)).lastrowid
    con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', ?, ?, ?)", (f"event {kind}", shown["text"], at))
    return eid


def feed(con, since: int) -> dict:
    rows = con.execute("SELECT * FROM events WHERE id > ? ORDER BY id DESC LIMIT 100", (since,)).fetchall()
    last = con.execute("SELECT COALESCE(MAX(id), 0) n FROM events").fetchone()["n"]
    out = []
    for r in rows:
        body = json.loads(r["payload"] or "{}")
        out.append({"id": r["id"], "kind": r["kind"], "text": body.get("text"), "at": r["at"]})
    return {"latest": last, "events": out}


# ---------- the one-minute sweep (C16) ----------

_seen: dict[int, bool] = {}


def sweep_once() -> None:
    """Releases holds that ran out, stops jobs whose time is over, and writes a feed entry when a joined machine
    goes quiet or comes back. Runs every EXPIRY_SWEEP_S seconds beside the server; reads do the same on their own."""
    from .. import db
    from ..agents.registry import is_up
    from .routes import expire, label
    with db.transaction() as con:
        expire(con)
        for r in con.execute("SELECT * FROM machines WHERE agent_token IS NOT NULL").fetchall():
            m, up = dict(r), is_up(dict(r))
            if m["id"] in _seen and _seen[m["id"]] != up:
                shown = {"text": f"{label(m)} {'came back' if up else 'went quiet and is down'}", "machine_id": m["id"]}
                record(con, "machine_up" if up else "machine_down", {"machine_id": m["id"], "by": "heartbeat"}, shown)
            _seen[m["id"]] = up


def start_sweeper(every_s: int) -> None:
    import threading
    import time

    def loop():
        while True:
            time.sleep(every_s)
            try:
                sweep_once()
            except Exception as e:          # a busy database or a bad row must not stop the sweep
                print(f"sweep skipped: {e}")
    threading.Thread(target=loop, name="vitals-sweep", daemon=True).start()
