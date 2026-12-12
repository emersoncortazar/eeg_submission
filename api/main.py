from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import db, settings
from .capacity.routes import router as capacity_router
from .matcher.routes import router as matcher_router
from .plan.routes import router as plan_router

app = FastAPI(title="Vitals")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
db.init()

app.include_router(matcher_router)
app.include_router(capacity_router)
app.include_router(plan_router)


@app.get("/health")
def health():
    return {"ok": True, "stub_routes": True}
