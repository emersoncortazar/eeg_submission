"""Capacity, partners and deals (Sacha's area). Minimal real versions that start from an empty database.

Not built here yet: spreadsheet import, the events feed, shapes above one machine, and the fragmented count.
"""
import math
import re
import secrets
from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, Request

from .. import db, settings
from ..agents import jobs
from ..agents.registry import is_up
from ..common import PERIOD, Fail, caller, desk, iso, not_built, now, parse, partner, period_start, viewer

router = APIRouter()
OPEN = ("requested", "approved")


# ---------- counting ----------

def expire(con) -> None:
    """Holds past their time on deals still waiting are released."""
    late = con.execute("SELECT h.deal_id FROM holds h JOIN deals d ON d.id = h.deal_id"
                       " WHERE h.released = 0 AND d.status = 'requested' AND h.expires_at < ?", (iso(now()),)).fetchall()
    for r in late:
        release(con, r["deal_id"], "expired")
    jobs.sweep(con)


def release(con, deal_id: int, status: str) -> None:
    """Gives the GPUs back. If the deal was being served on a real machine, the machine is told to stop."""
    jobs.stop_serving(con, deal_id, f"deal {status}")
    con.execute("UPDATE deals SET status = ? WHERE id = ?", (status, deal_id))
    con.execute("UPDATE holds SET released = 1 WHERE deal_id = ?", (deal_id,))
    con.execute("DELETE FROM placements WHERE kind = 'hold' AND ref_id = ?", (deal_id,))


def placed(con, machine_id: int, start: str, end: str) -> list[dict]:
    """What sits on a machine at any point in the window, with each deal's status.

    Something that has already ended does not count, even inside the current period,
    so a machine shows free the moment its task or deal is over.
    """
    return [dict(r) for r in con.execute(
        "SELECT p.gpus, p.end, CASE p.kind WHEN 'task' THEN 'task' WHEN 'commitment' THEN 'signed' WHEN 'rental' THEN 'signed' ELSE d.status END status"
        " FROM placements p LEFT JOIN deals d ON d.id = p.ref_id AND p.kind = 'hold'"
        " WHERE p.machine_id = ? AND p.start < ? AND p.end > ?", (machine_id, end, max(start, iso(now()))))]


def buffer_for(m: dict) -> int:
    """GPUs kept back for failures. None on a team machine: holding back its one GPU would leave nothing to sell."""
    if m["agent_token"] or not settings.BUFFER_PERCENT:
        return 0 if m["agent_token"] else settings.BUFFER_EXTRA
    return min(m["gpus"], math.ceil(m["gpus"] * settings.BUFFER_PERCENT / 100) + settings.BUFFER_EXTRA)


def arrived(m: dict, start: str) -> bool:
    """A machine from the Arrivals sheet counts only from its date."""
    return not m.get("available_from") or m["available_from"] <= start


def can_serve(m: dict) -> bool:
    """A machine that joined from a browser can be offered only once it has a model loaded in its tab."""
    return m["via"] != "browser" or bool(jobs.models_of(m))


def free(con, m: dict, start: str, end: str) -> int:
    if not is_up(m) or not can_serve(m) or not arrived(m, start):
        return 0
    return max(0, m["gpus"] - buffer_for(m) - sum(p["gpus"] for p in placed(con, m["id"], start, end)))


def no_chip(con) -> Fail:
    """A refusal that says what to connect when the machine type is unknown."""
    if not con.execute("SELECT 1 FROM machines LIMIT 1").fetchone():
        return Fail(404, "No machines are connected yet. Add a machine from the Machines tab or load a spreadsheet.",
                    "no_chip")
    return Fail(404, "That machine is not known here. Pick one from the list.", "no_chip")


def shape_of(v) -> int:
    """How many GPUs must sit together on one machine: 1, 2, 4 or 8."""
    if v in (None, ""):
        return 1
    try:
        n = int(v)
    except (TypeError, ValueError):
        n = 0
    if n not in (1, 2, 4, 8):
        raise Fail(400, "Say how many GPUs are needed together on one machine: 1, 2, 4 or 8.", "bad_shape")
    return n


def alternative(con, chip: str, count: int, start: str, end: str, partner_id: int | None,
                shape: int = 1) -> dict | None:
    """The nearest thing that can be offered instead: another machine type free for the same time."""
    if partner_id is not None:
        chips = [r["chip_id"] for r in con.execute("SELECT chip_id FROM allocations WHERE partner_id = ?", (partner_id,))]
    else:
        chips = sorted({m["chip_id"] for m in machines(con)})
    for c in chips:
        if c == chip:
            continue
        o = offer(con, c, start, end, partner_id, shape)
        if o["can_offer"] >= count:
            return {"chip": c, "name": o["name"], "count": o["can_offer"], "site": o.get("best_site")}
    return None


def machines(con, chip: str | None = None) -> list[dict]:
    q = ("SELECT m.*, s.name site_name FROM machines m LEFT JOIN sites s ON s.id = m.site_id"
         + (" WHERE m.chip_id = ?" if chip else "") + " ORDER BY m.id")
    return [dict(r) for r in con.execute(q, (chip,) if chip else ())]


def label(m: dict) -> str:
    """A joined machine is named by its owner. An imported one is named by its site."""
    return m["reported_name"] or m.get("site_name") or m["chip_id"]


def sites_of(ms: list[dict]) -> dict:
    """Machines grouped where a deal may be spread: an imported site, or one joined machine on its own."""
    out: dict = {}
    for m in ms:
        out.setdefault(("s", m["site_id"]) if m.get("site_id") else ("m", m["id"]), []).append(m)
    return out


def fit(con, ms: list[dict], count: int, shape: int, start: str, end: str) -> list[tuple[dict, int]] | None:
    """Places count GPUs, in groups of shape on one machine, on these machines (one site).
    Fullest machines first, so whole machines stay free for big requests. None if it does not fit."""
    room = sorted(((m, free(con, m, start, end) // shape * shape) for m in ms), key=lambda x: (x[1], x[0]["id"]))
    out, left = [], count
    for m, n in room:
        if left <= 0:
            break
        if n:
            take = min(n, left)
            out.append((m, take))
            left -= take
    return out if left <= 0 else None


def fragmented(m: dict, free_gpus: int) -> int:
    """C31: free GPUs on a machine that a usual request (USUAL_SHAPE together, or the whole machine if smaller)
    cannot use. A one-GPU machine is never fragmented."""
    return free_gpus % max(1, min(settings.USUAL_SHAPE, m["gpus"]))


def pool_left(con, chip: str, start: str, end: str, channel: str) -> int | None:
    """C32: what is left of the partners' or the sellers' share of a chip for this window. None when there is no split."""
    pct = settings.PARTNER_POOL_PERCENT
    if pct is None:
        return None
    owned = sum(m["gpus"] for m in machines(con, chip) if is_up(m) and arrived(m, start) and can_serve(m))
    size = math.floor(owned * (pct if channel == "partner" else 100 - pct) / 100)
    used = con.execute(f"SELECT COALESCE(SUM(p.gpus), 0) n FROM placements p JOIN deals d ON d.id = p.ref_id"
                       f" WHERE p.kind = 'hold' AND d.chip_id = ? AND d.status IN {OPEN} AND d.brought_by = ?"
                       f" AND p.start < ? AND p.end > ?", (chip, channel, end, max(start, iso(now())))).fetchone()["n"]
    return max(0, size - used)


def site_free(con, ms: list[dict], shape: int, start: str, end: str) -> int:
    return sum(free(con, m, start, end) // shape * shape for m in ms)


def allocation_left(con, partner_id: int, chip: str) -> int:
    a = con.execute("SELECT max_gpus FROM allocations WHERE partner_id = ? AND chip_id = ?", (partner_id, chip)).fetchone()
    if not a:
        return 0
    used = con.execute(f"SELECT COALESCE(SUM(count), 0) n FROM deals WHERE partner_id = ? AND chip_id = ?"
                       f" AND status IN {OPEN}", (partner_id, chip)).fetchone()["n"]
    return max(0, a["max_gpus"] - used)


def window(start: str | None, periods) -> tuple[str, str]:
    if not isinstance(periods, int) or isinstance(periods, bool) or not 1 <= periods <= 520:
        raise Fail(400, "Say how long the deal runs, as a whole number of periods.", "bad_periods")
    s = period_start(parse(start) or now())
    return iso(s), iso(s + periods * PERIOD)


def offer(con, chip: str, start: str, end: str, partner_id: int | None, shape: int = 1) -> dict:
    ms = machines(con, chip)
    groups = list(sites_of(ms).values())
    best = max(groups, key=lambda g: site_free(con, g, shape, start, end), default=None)
    n = site_free(con, best, shape, start, end) if best else 0
    if partner_id is not None:
        n = min(n, allocation_left(con, partner_id, chip))
    pool = pool_left(con, chip, start, end, "partner" if partner_id is not None else "seller")
    if pool is not None:
        n = min(n, pool // shape * shape)
    first = best[0] if best else None
    out = {"chip": chip, "name": (first["reported_name"] or chip) if first else chip, "can_offer": n}
    if n:
        out["best_site"] = label(first)
    else:
        ends = [p["end"] for m in ms for p in placed(con, m["id"], start, end)]
        if ends and any(is_up(m) for m in ms):
            out["free_from"] = min(ends)
    return out


# ---------- capacity ----------

@router.get("/capacity", dependencies=[Depends(viewer)])
def capacity(periods: int = 12):
    con = db.connect()
    expire(con)
    first, rows = period_start(now()), []
    for m in machines(con):
        up, cells = is_up(m), []
        for i in range(max(1, min(periods, 52))):
            s, e = iso(first + i * PERIOD), iso(first + (i + 1) * PERIOD)
            on = placed(con, m["id"], s, e)
            held = sum(p["gpus"] for p in on if p["status"] == "requested")
            task = sum(p["gpus"] for p in on if p["status"] == "task")
            sold = sum(p["gpus"] for p in on if p["status"] not in ("requested", "task"))
            buf = buffer_for(m)
            if not arrived(m, s):        # not here yet: owns nothing in this period
                cells.append({"period": s, "owned": 0, "sold": 0, "held": 0, "task": 0, "down": 0, "buffer": 0,
                              "free": 0, "fragmented": 0})
                continue
            cells.append({"period": s, "owned": m["gpus"], "sold": sold, "held": held, "task": task,
                          "down": 0 if up else m["gpus"], "buffer": buf,
                          "free": (f := max(0, m["gpus"] - buf - held - sold - task) if up else 0),
                          "fragmented": fragmented(m, f)})
        rows.append({"machine_id": m["id"], "site": label(m), "chip": m["reported_chip"] or m["chip_id"],
                     "up": up, "via": m["via"] or "agent", "serves": can_serve(m), "running": m["agent_status"] if up else None, "periods": cells})
    con.close()
    return {"last_updated": iso(now()), "period_minutes": settings.PERIOD_MINUTES, "rows": rows}


@router.get("/allocable")
def allocable(start: str | None = None, periods: int = 6, shape: int = 1, who: dict | None = Depends(caller)):
    s, e, shape = *window(start, periods), shape_of(shape)
    con = db.connect()
    expire(con)
    if who:
        chips = [r["chip_id"] for r in con.execute("SELECT chip_id FROM allocations WHERE partner_id = ?", (who["id"],))]
    else:
        chips = sorted({m["chip_id"] for m in machines(con)})
    out = [offer(con, c, s, e, who["id"] if who else None, shape) for c in chips]
    con.close()
    return {"last_updated": iso(now()), "chips": out}


@router.get("/partner/{token}/capacity")
def partner_capacity(token: str):
    return allocable(None, 6, 1, partner(token))


@router.post("/check")
def check(body: dict, who: dict | None = Depends(caller)):
    s, e = window(body.get("start"), body.get("periods"))
    con = db.connect()
    expire(con)
    count = body.get("count") if isinstance(body.get("count"), int) and body["count"] > 0 else 1
    shape = shape_of(body.get("shape"))
    if not machines(con, str(body.get("chip"))):
        err = no_chip(con)
        con.close()
        raise err
    o = offer(con, str(body.get("chip")), s, e, who["id"] if who else None, shape)
    ok = o["can_offer"] >= count
    alt = None if ok else alternative(con, str(body.get("chip")), count, s, e, who["id"] if who else None, shape)
    con.close()
    return {"ok": ok, "site": o.get("best_site") if ok else None, "earliest": None if ok else o.get("free_from"),
            "alternative": alt}


@router.get("/template.xlsx")
def template():
    """The empty spreadsheet to fill in (C2). Headers only; no rows."""
    from pathlib import Path
    from fastapi.responses import FileResponse
    return FileResponse(Path(__file__).resolve().parents[2] / "data" / "template.xlsx", filename="vitals-template.xlsx",
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


@router.post("/import", dependencies=[Depends(desk)])
async def import_sheet(request: Request):
    """The .xlsx file is the request body. Loads all of it or none of it."""
    from .importer import Undo, load
    data = await request.body()
    if not data:
        raise Fail(400, "Choose a spreadsheet to load. Start from data/template.xlsx.", "no_file")
    if len(data) > 10_000_000:
        raise Fail(400, "That file is larger than 10 MB.", "too_big")
    try:
        with db.transaction() as con:
            expire(con)
            out = load(con, data)
            if "errors" in out:
                raise Undo(None)
    except Undo as u:
        errors = out["errors"] if u.error is None else [u.error]
        raise Fail(400, f"Nothing was loaded. {errors[0]['message']}." + (f" {len(errors) - 1} more below." if len(errors) > 1 else ""),
                   "bad_rows", errors=errors)
    return {"ok": True, "last_updated": iso(now()), **out}


@router.post("/events", dependencies=[Depends(desk)])
def add_event(body: dict):
    """C38: something changed in the fleet. Counts are worked out on read, so every screen is new on its next refresh."""
    from . import events
    kind, payload = str(body.get("kind") or ""), body.get("payload") or {}
    if not isinstance(payload, dict):
        raise Fail(400, "The payload must be an object.", "bad_event")
    with db.transaction() as con:
        shown = events.apply(con, kind, payload)
        eid = events.record(con, kind, payload, shown)
    return {"ok": True, "id": eid, "text": shown["text"], "last_updated": iso(now())}


@router.get("/events", dependencies=[Depends(desk)])
def list_events(since: int = 0):
    """What changed after event `since`. A screen can poll this and reload only when `latest` moves."""
    from . import events
    con = db.connect()
    out = events.feed(con, since)
    con.close()
    return {"last_updated": iso(now()), **out}


# ---------- partners ----------

def partner_view(con, p: dict) -> dict:
    allocs = [{"chip": a["chip_id"], "max_gpus": a["max_gpus"],
               "used": a["max_gpus"] - allocation_left(con, p["id"], a["chip_id"])}
              for a in con.execute("SELECT * FROM allocations WHERE partner_id = ?", (p["id"],))]
    return {"id": p["id"], "name": p["name"], "kind": p["kind"], "token": p["token"],
            "link": f"/p/{p['token']}", "allocations": allocs}


def set_allocs(con, partner_id: int, allocations) -> None:
    con.execute("DELETE FROM allocations WHERE partner_id = ?", (partner_id,))
    for a in allocations or []:
        if not a.get("chip") or not isinstance(a.get("max_gpus"), int) or a["max_gpus"] < 0:
            raise Fail(400, "Each thing a partner may sell needs a machine or chip and a whole number.", "bad_allocation")
        con.execute("INSERT OR REPLACE INTO allocations VALUES (?, ?, ?)", (partner_id, a["chip"], a["max_gpus"]))


@router.get("/partners", dependencies=[Depends(desk)])
def partners():
    con = db.connect()
    out = [partner_view(con, dict(p)) for p in con.execute("SELECT * FROM partners ORDER BY id")]
    con.close()
    return {"partners": out}


@router.post("/partners", dependencies=[Depends(desk)])
def add_partner(body: dict):
    name = str(body.get("name") or "").strip()
    if not name:
        raise Fail(400, "The partner needs a name.", "no_name")
    with db.transaction() as con:
        pid = con.execute("INSERT INTO partners (name, kind, token) VALUES (?, ?, ?)",
                          (name, body.get("kind") or "integrator", secrets.token_urlsafe(24))).lastrowid
        set_allocs(con, pid, body.get("allocations"))
        p = partner_view(con, dict(con.execute("SELECT * FROM partners WHERE id = ?", (pid,)).fetchone()))
    return {"id": pid, "token": p["token"], "link": p["link"]}


@router.put("/partners/{partner_id}/allocations", dependencies=[Depends(desk)])
def set_allocations(partner_id: int, body: dict):
    with db.transaction() as con:
        if not con.execute("SELECT 1 FROM partners WHERE id = ?", (partner_id,)).fetchone():
            raise Fail(404, "There is no such partner.", "no_partner")
        set_allocs(con, partner_id, body.get("allocations"))
    return {"ok": True}


# ---------- deals ----------

def customer_key(name: str) -> str:
    words = re.sub(r"[^a-z0-9 ]", "", name.lower()).split()
    while words and words[-1] in {"inc", "llc", "ltd", "corp", "co", "company", "group"}:
        words.pop()
    return " ".join(words)


def clock(t: str) -> str:
    return datetime.fromisoformat(t.replace("Z", "+00:00")).strftime("%H:%M UTC on %B %d").replace(" 0", " ")


@router.post("/deals")
def register(body: dict, who: dict | None = Depends(caller)):
    customer = str(body.get("end_customer") or "").strip()
    chip, count = str(body.get("chip") or ""), body.get("count")
    if not customer:
        raise Fail(400, "Add the name of the customer this is for.", "no_customer")
    if len(customer) > 200:
        raise Fail(400, "The customer's name is too long. Keep it under 200 letters.", "long_customer")
    if not isinstance(count, int) or isinstance(count, bool) or count < 1:
        raise Fail(400, "The number of GPUs must be a whole number, at least 1.", "bad_count")
    if count > 100000:
        raise Fail(400, "That is more GPUs than any fleet here has. Check the number.", "bad_count")
    if not who and body.get("partner_id") is not None:     # the desk registering for one of its partners
        pid = body["partner_id"]
        con = db.connect()
        row = con.execute("SELECT * FROM partners WHERE id = ?", (pid,)).fetchone() \
            if isinstance(pid, int) and not isinstance(pid, bool) else None
        con.close()
        if not row:
            raise Fail(404, "That partner is not registered. Add them on the Partners tab first.", "no_partner")
        who = dict(row)
    if not who and not str(body.get("seller_name") or "").strip():
        raise Fail(400, "Add the name of the seller registering this.", "no_seller")
    s, e = window(body.get("start"), body.get("periods"))
    with db.transaction() as con:       # BEGIN IMMEDIATE: two registrations cannot both pass the check
        expire(con)
        ms = machines(con, chip)
        if not ms:
            raise no_chip(con)
        name = label(ms[0])
        seller = None if who else str(body["seller_name"]).strip()
        same = con.execute(     # a double click or a second tab: hand back the deal just made instead of a second one
            "SELECT d.id, h.expires_at, m.reported_name machine, st.name site FROM deals d"
            " LEFT JOIN holds h ON h.deal_id = d.id"
            " LEFT JOIN (SELECT ref_id, MIN(machine_id) machine_id FROM placements WHERE kind = 'hold' GROUP BY ref_id) pl"
            " ON pl.ref_id = d.id LEFT JOIN machines m ON m.id = pl.machine_id LEFT JOIN sites st ON st.id = m.site_id"
            " WHERE d.status = 'requested' AND d.end_customer_key = ? AND d.chip_id = ? AND d.count = ? AND d.start = ?"
            " AND d.periods = ? AND COALESCE(d.partner_id, -1) = ? AND COALESCE(d.seller_name, '') = ? AND d.created_at > ?",
            (customer_key(customer), chip, count, s, body["periods"], who["id"] if who else -1, seller or "",
             iso(now() - timedelta(seconds=settings.DUPLICATE_WINDOW_S)))).fetchone()
        if same:
            return {"deal_id": same["id"], "status": "requested", "duplicate": True,
                    "hold": {"expires_at": same["expires_at"], "site": same["machine"] or same["site"]},
                    "message": "This deal was already registered a moment ago. It is the same request, held once."}
        model = str(body.get("model_id") or "").strip() or None
        if model and any(x["agent_token"] for x in ms) and not any(model in jobs.models_of(x) for x in ms):
            raise Fail(400, f"{name} does not have {model}. Pick one of the models it lists.", "no_model")
        if who:
            left = allocation_left(con, who["id"], chip)
            if left < count:
                raise Fail(409, f"You can register up to {left} more on {name}." if left
                           else f"{name} is not in what you may sell, or you already hold all of it.", "allocation")
        shape = shape_of(body.get("shape"))
        if count % shape:
            raise Fail(400, f"The number of GPUs must be a multiple of {shape}, the number needed together.", "bad_shape")
        channel = "partner" if who else "seller"
        pool = pool_left(con, chip, s, e, channel)
        if pool is not None and pool < count:
            raise Fail(409, f"The {channel}s' share of {name} has {pool} GPUs left for that time."
                       f" The rest is kept for {'Lightning sellers' if who else 'partners'}.", "pool", left=pool)
        spots = None
        for group in sorted(sites_of(ms).values(), key=lambda g: -site_free(con, g, shape, s, e)):
            spots = fit(con, group, count, shape, s, e)
            if spots:
                break
        if not spots:
            alt = alternative(con, chip, count, s, e, who["id"] if who else None, shape)
            instead = f" {alt['name']} is free for the same time." if alt else ""
            if not any(is_up(x) for x in ms):
                raise Fail(409, f"{name} is not connected right now.{instead}", "down", alternative=alt)
            ends = [p["end"] for x in ms for p in placed(con, x["id"], s, e)]
            earliest = min(ends) if ends else None
            raise Fail(409, f"{name} is not free then." + (f" It is free from {clock(earliest)}." if earliest else "")
                       + instead, "not_enough", earliest=earliest, alternative=alt)
        key, expires = customer_key(customer), iso(now() + timedelta(minutes=settings.HOLD_MINUTES))
        deal = con.execute(
            "INSERT INTO deals (brought_by, partner_id, seller_name, end_customer, end_customer_key, chip_id, count,"
            " shape, start, periods, chance, status, created_at, model_id) VALUES (?,?,?,?,?,?,?,?,?,?,?,'requested',?,?)",
            ("partner" if who else "seller", who["id"] if who else None, None if who else body["seller_name"].strip(),
             customer, key, chip, count, shape, s, body["periods"], settings.CHANCE_REQUESTED,
             iso(now()), model)).lastrowid
        m = spots[0][0]
        con.execute("INSERT INTO holds (deal_id, site_id, chip_id, count, shape, start, periods, expires_at)"
                    " VALUES (?,?,?,?,?,?,?,?)", (deal, m.get("site_id"), chip, count, shape, s, body["periods"], expires))
        for x, n in spots:
            con.execute("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'hold', ?, ?, ?)",
                        (x["id"], n, deal, s, e))
        since = iso(now() - timedelta(days=settings.CONFLICT_WINDOW_DAYS))
        others = [r["id"] for r in con.execute(
            "SELECT id FROM deals WHERE end_customer_key = ? AND id != ? AND created_at > ?"
            " AND (COALESCE(partner_id, -1) != ? OR COALESCE(seller_name, '') != ?)",
            (key, deal, since, who["id"] if who else -1, "" if who else body["seller_name"].strip()))]
        if others:
            con.execute(f"UPDATE deals SET conflict = 1 WHERE id IN ({','.join('?' * (len(others) + 1))})", (deal, *others))
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES (?, 'register', ?, ?)",
                    (who["name"] if who else "desk", f"deal {deal}", iso(now())))
    message = f"Held for {settings.HOLD_MINUTES} minutes. The desk will confirm."
    if others:
        message += " This customer is already registered. The desk will contact you."
    return {"deal_id": deal, "status": "requested", "hold": {"expires_at": expires, "site": label(m)}, "message": message}


@router.get("/deals")
def deals(who: dict | None = Depends(caller)):
    con = db.connect()
    expire(con)
    rows = con.execute(
        "SELECT d.*, h.expires_at, p.name partner, COALESCE(m.reported_name, st.name) machine FROM deals d"
        " LEFT JOIN holds h ON h.deal_id = d.id LEFT JOIN partners p ON p.id = d.partner_id"
        " LEFT JOIN (SELECT ref_id, MIN(machine_id) machine_id FROM placements WHERE kind = 'hold' GROUP BY ref_id) pl"
        " ON pl.ref_id = d.id LEFT JOIN machines m ON m.id = pl.machine_id LEFT JOIN sites st ON st.id = m.site_id"
        + (" WHERE d.partner_id = ?" if who else "") + " ORDER BY d.id DESC", (who["id"],) if who else ()).fetchall()
    names = {m["chip_id"]: m["reported_name"] or m["chip_id"] for m in machines(con)}
    out = []
    for r in rows:
        d = {"id": r["id"], "end_customer": r["end_customer"], "chip": r["chip_id"],
             "chip_name": names.get(r["chip_id"], r["chip_id"]), "count": r["count"], "shape": r["shape"],
             "site": r["machine"], "start": r["start"], "periods": r["periods"], "status": r["status"],
             "created_at": r["created_at"], "hold_expires_at": r["expires_at"] if r["status"] == "requested" else None,
             "conflict": bool(r["conflict"]), "model_id": r["model_id"]}
        j = con.execute("SELECT * FROM jobs WHERE deal_id = ? AND kind = 'serve' ORDER BY id DESC LIMIT 1",
                        (r["id"],)).fetchone()
        d["job"] = {"id": j["id"], "status": j["status"], "tokens_per_s": j["tokens_per_s"], "note": j["note"],
                    "stopping": bool(j["stop_state"])} if j else None
        if not who:      # only the desk sees who brought a deal and what it collides with
            d.update(brought_by=r["brought_by"], partner=r["partner"], seller_name=r["seller_name"], chance=r["chance"],
                     conflicts_with=[x["id"] for x in con.execute(
                         "SELECT id FROM deals WHERE end_customer_key = ? AND id != ? AND conflict = 1",
                         (r["end_customer_key"], r["id"]))] if r["conflict"] else [])
        out.append(d)
    con.close()
    return {"deals": out}


@router.post("/deals/{deal_id}/try")
def try_it(deal_id: int, body: dict, who: dict | None = Depends(caller)):
    """Sends one question to the model a deal is serving and waits for the answer (up to TRY_TIMEOUT_S)."""
    prompt = str(body.get("prompt") or "").strip()
    if not prompt:
        raise Fail(400, "Type a question to send.", "no_prompt")
    con = db.connect()
    jobs.sweep(con)
    d = con.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
    if not d or (who and d["partner_id"] != who["id"]):
        con.close()
        raise Fail(404, "There is no such deal.", "no_deal")
    serve = jobs.serving_job(con, deal_id)
    con.close()
    if not serve:
        raise Fail(409, "Nothing is running for this deal yet. The model starts after the desk approves.", "not_running")
    j = jobs.ask(db.connect, deal_id, dict(serve), prompt[:2000])
    if j["status"] != "stopped":
        raise Fail(504 if j["note"] == "no answer in time" else 502,
                   "The machine did not answer." + (f" ({j['note']})" if j["note"] else ""), "no_answer")
    return {"deal_id": deal_id, "model_id": j["model_id"], "reply": j["reply"],
            "tokens_per_s": {"value": j["tokens_per_s"], "tag": "measured"}}


@router.post("/deals/{deal_id}/{action}", dependencies=[Depends(desk)])
def deal_action(deal_id: int, action: str):
    with db.transaction() as con:
        expire(con)
        d = con.execute("SELECT * FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not d:
            raise Fail(404, "There is no such deal.", "no_deal")
        if action == "approve" and d["status"] == "requested":
            con.execute("UPDATE deals SET status = 'approved', chance = ? WHERE id = ?", (settings.CHANCE_APPROVED, deal_id))
            jobs.start_serving(con, dict(d))      # starts the model when the deal sits on a real machine
        elif action == "decline" and d["status"] in OPEN:
            release(con, deal_id, "declined")
        elif action == "release" and d["status"] in ("approved", "signed"):
            release(con, deal_id, "released")
        elif action == "extend" and d["status"] == "requested":
            con.execute("UPDATE holds SET expires_at = ? WHERE deal_id = ?",
                        (iso(now() + timedelta(minutes=settings.HOLD_MINUTES)), deal_id))
        elif action == "sign" and d["status"] == "approved":
            con.execute("UPDATE deals SET status = 'signed', chance = 1 WHERE id = ?", (deal_id,))
        elif {"approve": "approved", "decline": "declined", "release": "released", "sign": "signed"}.get(action) == d["status"]:
            return {"deal_id": deal_id, "status": d["status"]}       # pressed twice: already done, nothing more to do
        elif action not in ("approve", "decline", "release", "extend", "sign"):
            raise Fail(404, "That is not something the desk can do to a deal.", "bad_action")
        else:
            raise Fail(409, f"This deal is {d['status']}, so that cannot be done.", "wrong_status")
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', ?, ?, ?)", (action, f"deal {deal_id}", iso(now())))
        status = con.execute("SELECT status FROM deals WHERE id = ?", (deal_id,)).fetchone()["status"]
    return {"deal_id": deal_id, "status": status}


HOLDING = ("requested", "approved", "signed")


def forget_deal(con, deal_id: int) -> None:
    """Removes a finished deal and everything kept for it."""
    con.execute("DELETE FROM placements WHERE kind = 'hold' AND ref_id = ?", (deal_id,))
    con.execute("DELETE FROM holds WHERE deal_id = ?", (deal_id,))
    con.execute("DELETE FROM jobs WHERE deal_id = ?", (deal_id,))
    con.execute("DELETE FROM deals WHERE id = ?", (deal_id,))


@router.delete("/deals/{deal_id}", dependencies=[Depends(desk)])
def remove_deal(deal_id: int):
    """Takes a finished deal off the desk. One that still holds a machine must be declined or released first."""
    with db.transaction() as con:
        expire(con)
        d = con.execute("SELECT status FROM deals WHERE id = ?", (deal_id,)).fetchone()
        if not d:
            raise Fail(404, "There is no such deal.", "no_deal")
        if d["status"] in HOLDING:
            raise Fail(409, "This deal still holds a machine. Decline or release it first.", "still_open")
        forget_deal(con, deal_id)
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', 'remove', ?, ?)", (f"deal {deal_id}", iso(now())))
    return {"ok": True}


@router.delete("/partners/{partner_id}", dependencies=[Depends(desk)])
def remove_partner(partner_id: int):
    """Removes a partner, its link and its finished deals. Refused while one of its deals still holds a machine."""
    with db.transaction() as con:
        expire(con)
        if not con.execute("SELECT 1 FROM partners WHERE id = ?", (partner_id,)).fetchone():
            raise Fail(404, "There is no such partner.", "no_partner")
        mine = con.execute("SELECT id, status FROM deals WHERE partner_id = ?", (partner_id,)).fetchall()
        if any(d["status"] in HOLDING for d in mine):
            raise Fail(409, "This partner has a deal that still holds a machine. Decline or release it first.", "still_open")
        for d in mine:
            forget_deal(con, d["id"])
        con.execute("DELETE FROM allocations WHERE partner_id = ?", (partner_id,))
        con.execute("DELETE FROM profiles WHERE partner_id = ?", (partner_id,))
        con.execute("DELETE FROM partners WHERE id = ?", (partner_id,))
        con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', 'remove', ?, ?)", (f"partner {partner_id}", iso(now())))
    return {"ok": True}
