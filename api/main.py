from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from . import db, settings
from .agents.registry import is_up
from .agents.routes import router as agents_router
from .capacity.routes import router as capacity_router
from .common import Fail
from .matcher.routes import router as matcher_router
from .plan.routes import router as plan_router

app = FastAPI(title="Vitals")
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])
db.init()


@app.exception_handler(Fail)
def fail(_, e: Fail):
    return JSONResponse(e.body, status_code=e.status)


for r in (matcher_router, capacity_router, agents_router, plan_router):
    app.include_router(r)


@app.get("/health")
def health():
    return {"ok": True}


@app.get("/status")
def status():
    """What is connected, for the line under the top bar. Open to everyone, so counts only."""
    con = db.connect()
    machines = [dict(m) for m in con.execute("SELECT * FROM machines")]
    chips = con.execute("SELECT COUNT(*) n, MAX(date_read) d FROM chips WHERE price_per_hour IS NOT NULL").fetchone()
    con.close()
    return {"machines_connected": sum(is_up(m) for m in machines), "published_chips": chips["n"],
            "price_list_read": chips["d"], "period_minutes": settings.PERIOD_MINUTES,
            "hold_minutes": settings.HOLD_MINUTES, "desk_locked": bool(settings.DESK_PASSCODE)}
