"""Plan routes (Emerson). Stubs until /capacity and /deals are real; the math is in forecast.py."""
from fastapi import APIRouter

from ..stubs import fake

router = APIRouter()


@router.get("/plan")
def plan(weeks: int = 12):
    return fake("plan")


@router.get("/calibration")
def calibration():
    return fake("calibration")
