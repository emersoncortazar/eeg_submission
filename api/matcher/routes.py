"""Matcher routes (Tin). Every route below is a stub returning a fixed response."""
from fastapi import APIRouter

from ..stubs import fake

router = APIRouter()


@router.post("/match")
def match(body: dict):
    return fake("match")


@router.get("/chips")
def chips():
    return fake("chips")


@router.post("/chips")
def add_chip(body: dict):
    return {"ok": True, "id": body.get("id")}


@router.get("/profiles")
def profiles():
    return fake("profiles")


@router.post("/profiles")
def add_profile(body: dict):
    return {"id": 1}


@router.get("/price-to-win")
def price_to_win():
    return fake("price-to-win")


@router.get("/measurements")
def measurements():
    return fake("measurements")


@router.post("/measurements")
def add_measurement(body: dict):
    return {"ok": True}
