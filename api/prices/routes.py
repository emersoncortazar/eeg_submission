"""GET /prices and POST /prices/refresh. Prices and specs are read from public pages; nothing is typed in here."""
from fastapi import APIRouter, Depends

from .. import db
from ..common import desk, iso, now
from . import feeds

router = APIRouter()

# name -> (reader, table). A reader takes read_at and returns rows, or raises ReadFailed.
READERS = {
    "azure": (lambda at: feeds.azure(at), "prices"),
    "wikipedia": (lambda at: feeds.wikipedia_specs(at), "specs"),
}


def refresh(names=None) -> dict:
    """Reads each source. A source that fails keeps its last good rows and their dates."""
    out = {}
    for name, (reader, table) in READERS.items():
        if names and name not in names:
            continue
        at = iso(now())
        try:
            rows = reader(at)
            error = None
        except feeds.ReadFailed as e:
            rows, error = None, str(e)
        except Exception as e:  # a page changed shape; keep the old numbers
            rows, error = None, f"Could not read it: {e.__class__.__name__}"
        with db.transaction() as con:
            if rows:
                for r in rows:
                    if table == "prices":
                        con.execute("INSERT OR REPLACE INTO prices (gpu, provider, price_per_hour, source_url, read_at, note)"
                                    " VALUES (?,?,?,?,?,?)", (r["gpu"], r["provider"], r["price_per_hour"],
                                                             r["source_url"], r["read_at"], r.get("note")))
                    else:
                        con.execute("INSERT OR REPLACE INTO specs (gpu, field, value, source_url, read_at)"
                                    " VALUES (?,?,?,?,?)", (r["gpu"], r["field"], r["value"], r["source_url"], r["read_at"]))
            old = con.execute("SELECT last_good FROM source_reads WHERE source = ?", (name,)).fetchone()
            con.execute("INSERT OR REPLACE INTO source_reads (source, last_good, last_try, error) VALUES (?,?,?,?)",
                        (name, at if rows else (old["last_good"] if old else None), at, error))
        out[name] = {"ok": bool(rows), "rows": len(rows or []), "error": error}
    return out


def snapshot() -> dict:
    con = db.connect()
    prices = [dict(r) for r in con.execute("SELECT * FROM prices ORDER BY gpu, provider")]
    specs = [dict(r) for r in con.execute("SELECT * FROM specs ORDER BY gpu, field")]
    reads = {r["source"]: {"last_good": r["last_good"], "last_try": r["last_try"], "error": r["error"]}
             for r in con.execute("SELECT * FROM source_reads")}
    con.close()
    out = {"prices": prices, "specs": specs, "last_read": reads}
    if not prices and not specs:
        out["empty"] = "No prices read yet. The desk can press Refresh to read the public price pages."
    return out


@router.get("/prices")
def get_prices():
    return snapshot()


@router.post("/prices/refresh", dependencies=[Depends(desk)])
def post_refresh():
    result = refresh()
    return {**snapshot(), "refresh": result}
