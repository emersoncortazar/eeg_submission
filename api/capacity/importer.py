"""Loads the operator's own spreadsheet (C6). The template is data/template.xlsx (C2).

All or nothing: if any row is wrong, nothing is loaded and every error names the sheet, the row and the reason.
A new import replaces what the last import loaded (its machines, commitments and deals) and adds or updates
partners by name. Machines that joined through the agent, and deals registered in the tool, are kept.

Inventory     site, chip, machines, gpus_per_machine       -> that many machines at that site
Arrivals      site, chip, count, date                      -> more machines, counted from that date
Commitments   customer, site, chip, count, start, end      -> GPUs already sold, placed machine by machine
Deals         brought_by, end_customer, chip, count, start, weeks, chance
                                                           -> approved deals, placed like a hold
Partners      name, kind, chips_allowed, max_gpus          -> partners and what each may sell
"""
import io
import re
import secrets
from datetime import date, datetime, timedelta, timezone

from openpyxl import load_workbook

from ..columns import SHEETS
from ..common import PERIOD, iso, now, period_start

KINDS = ("integrator", "software", "reseller")


class RowError(ValueError):
    pass


def text(v, col):
    s = "" if v is None else str(v).strip()
    if not s:
        raise RowError(f"{col} is empty")
    return s


def whole(v, col, least=0):
    if v is None or str(v).strip() == "":
        raise RowError(f"{col} is empty")
    try:
        f = float(str(v).replace(",", "").strip())
    except ValueError:
        raise RowError(f"{col} should be a number, not '{v}'") from None
    if f != int(f):
        raise RowError(f"{col} should be a whole number, not {v}")
    if f < least:
        raise RowError(f"{col} should be at least {least}, not {int(f)}")
    return int(f)


def day(v, col) -> datetime:
    if isinstance(v, datetime):
        v = v.date()
    if not isinstance(v, date):
        s = "" if v is None else str(v).strip()
        if not s:
            raise RowError(f"{col} is empty")
        try:
            v = date.fromisoformat(s[:10])
        except ValueError:
            raise RowError(f"{col} should be a date like 2027-01-19, not '{s}'") from None
    return datetime(v.year, v.month, v.day, tzinfo=timezone.utc)


def share(v, col):
    s = "" if v is None else str(v).strip()
    if not s:
        raise RowError(f"{col} is empty")
    try:
        f = float(s.rstrip("%")) / (100 if s.endswith("%") else 1)
    except ValueError:
        raise RowError(f"{col} should be a share like 0.6 or 60%, not '{s}'") from None
    if f > 1:
        f /= 100
    if not 0 <= f <= 1:
        raise RowError(f"{col} should be between 0 and 1, not {s}")
    return f


def chip_of(v, col, chips):
    c = text(v, col)
    hit = next((k for k in chips if k.lower() == c.lower().replace(" ", "")), None)
    if not hit:
        raise RowError(f"{col} '{c}' is not a chip this tool knows. Use one of: {', '.join(sorted(chips))}")
    return hit


def parse_row(sheet, get, chips):
    c = SHEETS[sheet]
    if sheet == "Inventory":
        r = {"site": text(get(c[0]), c[0]), "chip": chip_of(get(c[1]), c[1], chips),
             "machines": whole(get(c[2]), c[2], 1), "gpus": whole(get(c[3]), c[3], 1)}
        if r["gpus"] > 16:
            raise RowError(f"{c[3]} should be 16 or fewer, not {r['gpus']}")
        if r["machines"] > 10000:
            raise RowError(f"{c[2]} should be 10000 or fewer on one row")
        return r
    if sheet == "Arrivals":
        return {"site": text(get(c[0]), c[0]), "chip": chip_of(get(c[1]), c[1], chips),
                "count": whole(get(c[2]), c[2], 1), "date": day(get(c[3]), c[3])}
    if sheet == "Commitments":
        r = {"customer": text(get(c[0]), c[0]), "site": text(get(c[1]), c[1]), "chip": chip_of(get(c[2]), c[2], chips),
             "count": whole(get(c[3]), c[3], 1), "start": day(get(c[4]), c[4]), "end": day(get(c[5]), c[5])}
        if r["end"] < r["start"]:
            raise RowError("the end date is before the start date")
        r["end"] += timedelta(days=1)          # the end date is the last day used
        return r
    if sheet == "Deals":
        return {"brought_by": text(get(c[0]), c[0]), "customer": text(get(c[1]), c[1]),
                "chip": chip_of(get(c[2]), c[2], chips), "count": whole(get(c[3]), c[3], 1),
                "start": day(get(c[4]), c[4]), "periods": whole(get(c[5]), c[5], 1), "chance": share(get(c[6]), c[6])}
    if sheet == "Partners":
        kind = text(get(c[1]), c[1]).lower()
        if kind not in KINDS:
            raise RowError(f"{c[1]} should be one of {', '.join(KINDS)}, not '{kind}'")
        names = [x.strip() for x in re.split(r"[,;]", text(get(c[2]), c[2])) if x.strip()]
        allowed = [chip_of(x, c[2], chips) for x in names]
        most = [whole(x, c[3]) for x in re.split(r"[,;]", str(get(c[3]) if get(c[3]) is not None else "")) if x.strip()]
        if len(most) == 1:
            most = most * len(allowed)
        if len(most) != len(allowed):
            raise RowError(f"{c[3]} needs one number, or one number for each chip in {c[2]}")
        return {"name": text(get(c[0]), c[0]), "kind": kind, "allocations": list(zip(allowed, most))}
    raise KeyError(sheet)


def site_id(con, name: str) -> int:
    con.execute("INSERT OR IGNORE INTO sites (name) VALUES (?)", (name,))
    return con.execute("SELECT id FROM sites WHERE name = ?", (name,)).fetchone()["id"]


def fail(sheet, row, reason):
    where = f"Row {row} on {sheet}" if row else (sheet or "The file")
    return {"sheet": sheet, "row": row, "reason": reason, "message": f"{where}: {reason}"}


def read(data: bytes, chips) -> tuple[dict, list]:
    try:
        wb = load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    except Exception:
        return {}, [fail(None, None, "it could not be opened as an .xlsx spreadsheet. Start from data/template.xlsx")]
    good, errors = {s: [] for s in SHEETS}, []
    names = {n.strip().lower(): n for n in wb.sheetnames}
    for sheet, cols in SHEETS.items():
        real = names.get(sheet.lower())
        if real is None:
            errors.append(fail(sheet, None, f"the sheet '{sheet}' is missing"))
            continue
        rows = list(wb[real].iter_rows(values_only=True))
        header = [("" if h is None else str(h).strip().lower()) for h in (rows[0] if rows else [])]
        missing = [c for c in cols if c.lower() not in header]
        if missing:
            errors += [fail(sheet, 1, f"the column '{c}' is missing") for c in missing]
            continue
        at = {c: header.index(c.lower()) for c in cols}
        for n, values in enumerate(rows[1:], start=2):
            if all(v is None or str(v).strip() == "" for v in values):
                continue

            def get(col, values=values):
                return values[at[col]] if at[col] < len(values) else None
            try:
                good[sheet].append({**parse_row(sheet, get, chips), "row": n})
            except RowError as e:
                errors.append(fail(sheet, n, str(e)))
    if not errors:
        seen = set()
        for r in good["Inventory"]:
            if (r["site"], r["chip"]) in seen:
                errors.append(fail("Inventory", r["row"], f"{r['chip']} at {r['site']} is listed twice"))
            seen.add((r["site"], r["chip"]))
        known = seen | {(r["site"], r["chip"]) for r in good["Arrivals"]}
        for r in good["Commitments"]:
            if (r["site"], r["chip"]) not in known:
                errors.append(fail("Commitments", r["row"], f"there are no {r['chip']} machines at {r['site']}"))
    return good, errors


def load(con, data: bytes) -> dict:
    """Runs inside the caller's write transaction. Returns {"loaded": counts} or {"errors": [...]}."""
    from .routes import fit, machines, sites_of     # here to avoid a circular import
    chips = {r["id"] for r in con.execute("SELECT id FROM chips")}
    good, errors = read(data, chips)
    if errors:
        return {"errors": errors}

    # Deals registered in the tool that sit on imported machines are put back after the reload.
    kept = con.execute("SELECT DISTINCT d.* FROM deals d JOIN placements p ON p.kind = 'hold' AND p.ref_id = d.id"
                       " JOIN machines m ON m.id = p.machine_id WHERE m.source = 'import'"
                       " AND COALESCE(d.source, '') != 'import' AND d.status IN ('requested', 'approved', 'signed')").fetchall()
    con.execute("DELETE FROM placements WHERE machine_id IN (SELECT id FROM machines WHERE source = 'import')"
                " OR kind = 'commitment' OR (kind = 'hold' AND ref_id IN (SELECT id FROM deals WHERE source = 'import'))")
    con.execute("DELETE FROM holds WHERE deal_id IN (SELECT id FROM deals WHERE source = 'import')")
    con.execute("DELETE FROM deals WHERE source = 'import'")
    con.execute("DELETE FROM commitments")
    con.execute("DELETE FROM machines WHERE source = 'import'")

    def site(name):
        return site_id(con, name)

    size = {}
    for r in good["Inventory"]:
        sid, size[(r["site"], r["chip"])] = site(r["site"]), r["gpus"]
        con.executemany("INSERT INTO machines (site_id, chip_id, gpus, status, source, via) VALUES (?, ?, ?, 'up', 'import', 'import')",
                        [(sid, r["chip"], r["gpus"])] * r["machines"])
    arrived = 0
    for r in good["Arrivals"]:
        per = size.get((r["site"], r["chip"]), 8)
        sid, left = site(r["site"]), r["count"]
        while left > 0:
            con.execute("INSERT INTO machines (site_id, chip_id, gpus, status, available_from, source, via)"
                        " VALUES (?, ?, ?, 'up', ?, 'import', 'import')", (sid, r["chip"], min(per, left), iso(r["date"])))
            left -= per
            arrived += 1

    for r in sorted(good["Commitments"], key=lambda r: (r["start"], -r["count"])):
        sid = site(r["site"])
        ms = [m for m in machines(con, r["chip"]) if m["site_id"] == sid]
        s, e = iso(r["start"]), iso(r["end"])
        spots = fit(con, ms, r["count"], 1, s, e)
        if not spots:
            return undo(fail("Commitments", r["row"], f"{r['count']} {r['chip']} do not fit at {r['site']} then: "
                                                      "the inventory has fewer free for those dates"))
        cid = con.execute("INSERT INTO commitments (customer, site_id, chip_id, count, shape, start, end) VALUES (?,?,?,?,1,?,?)",
                          (r["customer"], sid, r["chip"], r["count"], s, e)).lastrowid
        con.executemany("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'commitment', ?, ?, ?)",
                        [(m["id"], n, cid, s, e) for m, n in spots])

    partners = 0
    for r in good["Partners"]:
        old = con.execute("SELECT id FROM partners WHERE name = ?", (r["name"],)).fetchone()
        pid = old["id"] if old else con.execute("INSERT INTO partners (name, kind, token) VALUES (?, ?, ?)",
                                                (r["name"], r["kind"], secrets.token_urlsafe(24))).lastrowid
        con.execute("UPDATE partners SET kind = ? WHERE id = ?", (r["kind"], pid))
        con.execute("DELETE FROM allocations WHERE partner_id = ?", (pid,))
        con.executemany("INSERT OR REPLACE INTO allocations VALUES (?, ?, ?)", [(pid, c, n) for c, n in r["allocations"]])
        partners += 1

    def place(chip, count, shape, s, e):
        for group in sites_of(machines(con, chip)).values():
            spots = fit(con, group, count, shape, s, e)
            if spots:
                return spots
        return None

    from .routes import customer_key
    for r in good["Deals"]:
        s0 = period_start(r["start"])
        s, e = iso(s0), iso(s0 + r["periods"] * PERIOD)
        spots = place(r["chip"], r["count"], 1, s, e)
        if not spots:
            return undo(fail("Deals", r["row"], f"{r['count']} {r['chip']} are not free for that time"))
        p = con.execute("SELECT id FROM partners WHERE name = ?", (r["brought_by"],)).fetchone()
        did = con.execute(
            "INSERT INTO deals (brought_by, partner_id, seller_name, end_customer, end_customer_key, chip_id, count, shape,"
            " site_id, start, periods, chance, status, created_at, source) VALUES (?,?,?,?,?,?,?,1,?,?,?,?,'approved',?,'import')",
            ("partner" if p else "seller", p["id"] if p else None, None if p else r["brought_by"], r["customer"],
             customer_key(r["customer"]), r["chip"], r["count"], spots[0][0]["site_id"], s, r["periods"], r["chance"],
             iso(now()))).lastrowid
        con.executemany("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'hold', ?, ?, ?)",
                        [(m["id"], n, did, s, e) for m, n in spots])

    for d in kept:          # deals from the tool that sat on the old imported machines
        con.execute("DELETE FROM placements WHERE kind = 'hold' AND ref_id = ?", (d["id"],))
        s = d["start"]
        e = iso(datetime.fromisoformat(s.replace("Z", "+00:00")) + d["periods"] * PERIOD)
        spots = place(d["chip_id"], d["count"], d["shape"] or 1, s, e)
        if not spots:
            return undo(fail(None, None, f"deal {d['id']} for {d['end_customer']} would no longer fit. "
                                         "Release or decline it first, then load the file again"))
        con.executemany("INSERT INTO placements (machine_id, gpus, kind, ref_id, start, end) VALUES (?, ?, 'hold', ?, ?, ?)",
                        [(m["id"], n, d["id"], s, e) for m, n in spots])

    counts = {"machines": sum(r["machines"] for r in good["Inventory"]) + arrived,
              "commitments": len(good["Commitments"]), "deals": len(good["Deals"]), "partners": partners}
    con.execute("INSERT INTO audit (who, action, detail, at) VALUES ('desk', 'import', ?, ?)", (str(counts), iso(now())))
    return {"loaded": counts}


class Undo(Exception):
    def __init__(self, error):
        self.error = error


def undo(error):
    """Raised so the caller's transaction rolls back everything this import did."""
    raise Undo(error)

