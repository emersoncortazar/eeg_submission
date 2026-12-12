"""Shared helpers: time, periods, plain-word errors, and who is asking."""
from datetime import datetime, timedelta, timezone

from fastapi import Header

from . import db, settings

PERIOD = timedelta(minutes=settings.PERIOD_MINUTES)
_MONDAY = datetime(1970, 1, 5, tzinfo=timezone.utc)   # periods are counted from a Monday


class Fail(Exception):
    """Becomes { "error": plain words, "code": short_code, ... } with a 4xx or 5xx status."""
    def __init__(self, status: int, error: str, code: str, **extra):
        self.status, self.body = status, {"error": error, "code": code, **extra}


def now() -> datetime:
    return datetime.now(timezone.utc)


def iso(t: datetime) -> str:
    return t.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def parse(s: str | None) -> datetime | None:
    if not s:
        return None
    try:
        t = datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        raise Fail(400, "That date or time could not be read.", "bad_time")
    return t if t.tzinfo else t.replace(tzinfo=timezone.utc)


def period_start(t: datetime) -> datetime:
    return _MONDAY + ((t - _MONDAY) // PERIOD) * PERIOD


def not_built(what: str):
    raise Fail(501, f"{what} is not built yet.", "not_built")


def desk(x_desk_passcode: str | None = Header(None)) -> None:
    if settings.DESK_PASSCODE and x_desk_passcode != settings.DESK_PASSCODE:
        raise Fail(401, "That passcode is not right.", "bad_passcode")


def viewer(x_desk_passcode: str | None = Header(None)) -> bool:
    """For screens that only show things. True for the desk, False for a visitor when the site is open for viewing."""
    if settings.OPEN_VIEW and settings.DESK_PASSCODE and x_desk_passcode != settings.DESK_PASSCODE:
        return False
    desk(x_desk_passcode)
    return True


def partner(x_partner_token: str | None = Header(None)) -> dict:
    con = db.connect()
    row = con.execute("SELECT * FROM partners WHERE token = ?", (x_partner_token or "",)).fetchone()
    con.close()
    if not row:
        raise Fail(401, "This link is not recognised. Ask the desk for a new one.", "bad_link")
    return dict(row)


def caller(x_partner_token: str | None = Header(None), x_desk_passcode: str | None = Header(None)) -> dict | None:
    """A partner (their row) when a partner token is sent, otherwise the desk (None)."""
    if x_partner_token:
        return partner(x_partner_token)
    desk(x_desk_passcode)
    return None
