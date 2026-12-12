from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from . import db, settings
from .agents.registry import is_up
from .agents.rent import router as rent_router
from .agents.routes import router as agents_router
from .capacity.routes import router as capacity_router
from .common import Fail
from .market.routes import router as market_router
from .matcher import routes as matcher
from .matcher import reader
from .matcher.reader import router as reader_router
from .matcher.routes import router as matcher_router
from .plan.routes import router as plan_router

@asynccontextmanager
async def lifespan(_app):
    """C16: expired holds are also released on a timer, not only when something is read."""
    if settings.EXPIRY_SWEEP_S > 0:
        from .capacity.events import start_sweeper
        start_sweeper(settings.EXPIRY_SWEEP_S)
    yield


app = FastAPI(title="Vitals", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=settings.ALLOWED_ORIGINS, allow_methods=["*"], allow_headers=["*"])
db.init()


@app.exception_handler(Fail)
def fail(_, e: Fail):
    return JSONResponse(e.body, status_code=e.status)


@app.exception_handler(RequestValidationError)
def unreadable(_, e: RequestValidationError):
    """A request the server could not read (not JSON, a word where a number goes) gets plain words too."""
    where = next((str(x["loc"][-1]) for x in e.errors() if x.get("loc")), None)
    return JSONResponse({"error": "The request could not be read" + (f": check '{where}'." if where else "."),
                         "code": "bad_request"}, status_code=400)


@app.exception_handler(StarletteHTTPException)
def http_error(_, e: StarletteHTTPException):
    words = {404: "There is nothing at this address.", 405: "This address does not take that kind of request."}
    return JSONResponse({"error": words.get(e.status_code, str(e.detail)), "code": f"http_{e.status_code}"},
                        status_code=e.status_code)


for r in (matcher_router, reader_router, capacity_router, agents_router, rent_router, plan_router, market_router):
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
            "hold_minutes": settings.HOLD_MINUTES, "desk_locked": bool(settings.DESK_PASSCODE),
            "recommend_ready": bool(getattr(matcher, "READY", False)), "reads_with_model": reader.ready(),
            "open_view": settings.OPEN_VIEW, "open_rent": settings.OPEN_RENT, "join_code_needed": bool(settings.JOIN_CODE)}


# When the web app has been built (cd web && npm run build), serve it from this same address,
# so one public address carries the partner links, the desk and the join page.
DIST = Path(__file__).resolve().parent.parent / "web" / "dist"
if (DIST / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=DIST / "assets"), name="assets")

    @app.middleware("http")
    async def web_app(request: Request, call_next):
        if request.method == "GET":
            name = request.url.path.lstrip("/")
            if name and "/" not in name and (DIST / name).is_file():
                return FileResponse(DIST / name)                      # favicon and the like
            if "text/html" in request.headers.get("accept", ""):
                return FileResponse(DIST / "index.html")              # a person opening a page, not a request for data
        return await call_next(request)
