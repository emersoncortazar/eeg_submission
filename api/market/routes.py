"""GPU prices and specs with their sources. Open to read; only the desk can make the server read the sources again."""
import logging
from datetime import timedelta
from threading import Lock, Thread

from fastapi import APIRouter, Depends
from fastapi.responses import JSONResponse

from .. import db, settings
from ..common import Fail, desk, iso, now
from . import reader

router = APIRouter()


def saved() -> dict:
    con = db.connect()
    rows = [dict(r) for r in con.execute("SELECT * FROM market ORDER BY gpu, provider, field")]
    con.close()
    link = ("note", "source_url", "read_at")
    return {"prices": [{"gpu": r["gpu"], "provider": r["provider"], "price_per_hour": r["value"], **{k: r[k] for k in link}}
                       for r in rows if r["field"] == "price_per_hour"],
            "specs": [{"gpu": r["gpu"], "field": r["field"], "value": r["value"], **{k: r[k] for k in link}}
                      for r in rows if r["field"] != "price_per_hour"],
            "last_read": max((r["read_at"] for r in rows), default=None)}


class _Refresh(Thread):
    """One read at a time in this server process. Never hold the lock during a network call."""
    def __init__(self):
        super().__init__(name="vitals-prices", daemon=True)
        self.problems: list[str] = []

    def run(self):
        try:
            _read_sources(self.problems)
        except Exception:
            logging.getLogger(__name__).exception("Price refresh failed")
            self.problems.append("The refresh stopped early. Check the dates on the saved values.")


_lock = Lock()
_job: _Refresh | None = None


@router.get("/prices")
def prices():
    with _lock:
        job = _job
    if job and job.is_alive():
        return {**saved(), "refreshing": True}
    if job and job.problems:
        return {**saved(), "problems": job.problems}
    return saved()


@router.post("/prices/refresh", dependencies=[Depends(desk)], responses={202: {"description": "Refresh in progress"}})
def refresh():
    """Return the completed read if fast. Otherwise serve saved rows while the desk polls GET /prices."""
    global _job
    with _lock:
        if _job is None or not _job.is_alive():
            last = saved()["last_read"]
            if last and last > iso(now() - timedelta(seconds=settings.PRICES_EVERY_S)):
                raise Fail(429, "The prices were read a moment ago. Try again in a minute.", "too_soon")
            _job = _Refresh()
            _job.start()
        job = _job
    job.join(timeout=0.2)
    if job.is_alive():
        return JSONResponse({**saved(), "refreshing": True}, status_code=202)
    return {**saved(), "problems": job.problems}


def _read_sources(problems: list[str]):
    """A source that fails keeps its last good numbers and their dates."""
    at = iso(now())
    for source in reader.sources()["read"]:
        try:
            if source["kind"] == "prices":
                got = [(p["gpu"], p["provider"], "price_per_hour", p["price_per_hour"], p["note"], p["source_url"], at) for p in reader.prices(source)]
            else:
                got = [(s["gpu"], source["provider"], s["field"], s["value"], s["note"], s["source_url"], at) for s in reader.specs(reader.page(source["url"]), source)]
            if not got:
                raise reader.Unreadable("none of our GPUs were found in it")
        except reader.Unreadable as e:
            problems.append(f"{source['provider']} was not read: {e}.")
            continue
        with db.transaction() as con:
            # A number the source no longer gives must not stay on as if it were current.
            fields = ("price_per_hour",) if source["kind"] == "prices" else tuple(reader.LIMITS)
            con.execute(f"DELETE FROM market WHERE provider = ? AND field IN ({','.join('?' * len(fields))})", (source["provider"], *fields))
            con.executemany("INSERT INTO market (gpu, provider, field, value, note, source_url, read_at) VALUES (?, ?, ?, ?, ?, ?, ?)", got)


@router.post("/prices/look", dependencies=[Depends(desk)])
def look(body: dict):
    """SS7: one GPU's price read from Azure's page in String's browser, with a screenshot. Not saved: it is proof to
    compare with the feed's number, not a second price."""
    from . import browser
    gpu = body.get("gpu") if isinstance(body, dict) else None
    if not isinstance(gpu, str):
        raise Fail(400, "Say which GPU, for example {\"gpu\": \"H100\"}.", "bad_gpu")
    try:
        return browser.look(gpu)
    except browser.LookFailed as e:
        raise Fail(502, str(e), "look_failed")
