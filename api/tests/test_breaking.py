"""P2: trying to break deals (double clicks, two tabs, odd numbers). P7: deals and holds survive a restart.
Every name below is a test input in a throwaway database."""
import threading

from fastapi.testclient import TestClient

from api import db
from api.main import app

from .conftest import DESK
from .test_import import book, send

DEAL = {"end_customer": "Test customer", "seller_name": "Test seller", "chip": "H100", "count": 2, "periods": 2}


def test_a_double_click_registers_one_deal(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    a = client.post("/deals", headers=DESK, json=DEAL).json()
    b = client.post("/deals", headers=DESK, json=DEAL).json()
    assert a["deal_id"] == b["deal_id"] and b["duplicate"] is True
    assert len(client.get("/deals", headers=DESK).json()["deals"]) == 1
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 6


def test_two_tabs_at_the_same_moment_register_one_deal(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    got = []
    ts = [threading.Thread(target=lambda: got.append(TestClient(app).post("/deals", headers=DESK, json=DEAL).json()))
          for _ in range(5)]
    for t in ts:
        t.start()
    for t in ts:
        t.join()
    assert len({g["deal_id"] for g in got}) == 1
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 6


def test_a_different_customer_or_count_is_a_new_deal(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    a = client.post("/deals", headers=DESK, json=DEAL).json()["deal_id"]
    b = client.post("/deals", headers=DESK, json={**DEAL, "count": 1}).json()["deal_id"]
    c = client.post("/deals", headers=DESK, json={**DEAL, "end_customer": "Other customer"}).json()["deal_id"]
    assert len({a, b, c}) == 3


def test_odd_numbers_are_refused_in_plain_words(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    for count in (0, -1, 1.5, "2", True, None, 10**9):
        r = client.post("/deals", headers=DESK, json={**DEAL, "count": count})
        assert (r.status_code, r.json()["code"]) == (400, "bad_count"), count
    for periods in (0, -3, 2.5, True, 10000):
        assert client.post("/deals", headers=DESK, json={**DEAL, "periods": periods}).json()["code"] == "bad_periods"
    assert client.post("/deals", headers=DESK, json={**DEAL, "end_customer": "x" * 500}).json()["code"] == "long_customer"
    assert client.post("/deals", headers=DESK, json={**DEAL, "start": "next tuesday"}).json()["code"] == "bad_time"
    assert client.post("/deals", headers=DESK, json={**DEAL, "shape": 3}).json()["code"] == "bad_shape"
    assert client.post("/deals", headers=DESK, json={**DEAL, "chip": "NOPE"}).json()["code"] == "no_chip"
    assert client.get("/deals", headers=DESK).json()["deals"] == []


def test_pressing_a_desk_button_twice_does_no_harm(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    d = client.post("/deals", headers=DESK, json=DEAL).json()["deal_id"]
    for action, status in (("approve", "approved"), ("sign", "signed"), ("release", "released")):
        assert client.post(f"/deals/{d}/{action}", headers=DESK).json()["status"] == status
        assert client.post(f"/deals/{d}/{action}", headers=DESK).json()["status"] == status
    assert client.post(f"/deals/{d}/approve", headers=DESK).json()["code"] == "wrong_status"
    assert client.post(f"/deals/{d}/explode", headers=DESK).json()["code"] == "bad_action"
    assert client.post("/deals/999/approve", headers=DESK).json()["code"] == "no_deal"


def test_deals_and_holds_survive_a_restart(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    held = client.post("/deals", headers=DESK, json=DEAL).json()["deal_id"]
    sold = client.post("/deals", headers=DESK, json={**DEAL, "end_customer": "Other customer", "count": 4}).json()["deal_id"]
    client.post(f"/deals/{sold}/approve", headers=DESK)
    before = client.get("/deals", headers=DESK).json()
    db.init()                                    # what the server does when it starts again
    after = TestClient(app).get("/deals", headers=DESK).json()
    assert after == before
    assert {d["id"]: d["status"] for d in after["deals"]} == {held: "requested", sold: "approved"}
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 2


def test_nothing_that_looks_like_a_secret_is_tracked():
    import importlib.util
    from pathlib import Path
    path = Path(__file__).resolve().parents[2] / "tools" / "check_secrets.py"
    spec = importlib.util.spec_from_file_location("check_secrets", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    assert mod.problems(mod.tracked()) == []
    assert mod.problems([".env"]) and mod.problems(["vitals.db"])


def test_unreadable_requests_and_empty_fleets_get_plain_words(client):
    r = client.post("/deals/abc/approve", headers=DESK)
    assert r.status_code == 400 and r.json()["code"] == "bad_request" and "deal_id" in r.json()["error"]
    r = client.post("/deals", headers={**DESK, "Content-Type": "application/json"}, content=b"not json")
    assert r.status_code == 400 and r.json()["code"] == "bad_request"
    assert client.get("/no-such-route", headers={"Accept": "application/json"}).json()["code"] == "http_404"
    r = client.post("/deals", headers=DESK, json=DEAL)
    assert r.json()["error"].startswith("No machines are connected yet.")
    assert client.post("/check", headers=DESK, json={"chip": "H100", "count": 1, "periods": 2}).json()["code"] == "no_chip"


def test_a_pasted_command_is_not_a_name(client):
    """Someone pasted the join line a second time, where the name goes, and the board showed "curl -sL ..."."""
    for name in ("curl -sL https://vitals-eeg.netlify.app/m | sh", "irm https://vitals-eeg.netlify.app/w | iex", "x" * 41):
        r = client.post("/agents/register", json={"name": name, "join_code": "test-join"})
        assert r.status_code == 400 and r.json()["code"] == "bad_name", name
    assert client.post("/agents/register", json={"name": "Maya's machine", "join_code": "test-join"}).status_code == 200
