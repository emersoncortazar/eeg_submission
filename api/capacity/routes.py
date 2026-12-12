"""Capacity, partners and deals routes (Sacha). All stubs returning fixed responses."""
from fastapi import APIRouter

from ..stubs import fake

router = APIRouter()


@router.post("/import")
def import_sheet():
    return fake("import")


@router.get("/capacity")
def capacity():
    return fake("capacity")


@router.get("/allocable")
def allocable():
    return fake("allocable")


@router.get("/partner/{token}/capacity")
def partner_capacity(token: str):
    return fake("allocable")


@router.post("/check")
def check(body: dict):
    return fake("check")


@router.get("/partners")
def partners():
    return fake("partners")


@router.post("/partners")
def add_partner(body: dict):
    return {"id": 6, "token": "sample-token-new", "link": "/p/sample-token-new"}


@router.put("/partners/{partner_id}/allocations")
def set_allocations(partner_id: int, body: dict):
    return {"ok": True}


@router.get("/deals")
def deals():
    return fake("deals")


@router.post("/deals")
def register_deal(body: dict):
    return fake("deal-created")


@router.post("/deals/{deal_id}/{action}")
def deal_action(deal_id: int, action: str):
    status = {"approve": "approved", "decline": "declined", "extend": "requested", "sign": "signed"}
    return {"deal_id": deal_id, "status": status.get(action, "requested")}


@router.post("/events")
def events(body: dict):
    return fake("events")
