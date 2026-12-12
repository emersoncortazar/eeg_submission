"""C33: 100 registrations at once. C34: nothing of another partner leaks through any route. C35: every route
answers in under a second. Every name below is a test input in a throwaway database."""
import random
import threading
import time

from fastapi.testclient import TestClient

from api import db
from api.capacity import routes as capacity
from api.common import Fail
from api.main import app

from .conftest import DESK
from .test_import import book, send


def test_a_hundred_registrations_at_once_never_oversell(client):
    send(client, book(Inventory=[["Test site", "H100", 4, 8], ["Other site", "H100", 2, 8]]))     # 48 GPUs
    rng, results = random.Random(7), []
    asks = [(rng.choice([1, 2, 4, 8]), rng.choice([1, 2, 4])) for _ in range(100)]

    def one(i, count, shape):
        count = max(shape, count // shape * shape)
        try:
            capacity.register({"end_customer": f"Customer {i}", "seller_name": f"Seller {i}", "chip": "H100",
                               "count": count, "shape": shape, "periods": 2}, None)
            results.append(count)
        except Fail as e:
            results.append(e.body["code"])

    threads = [threading.Thread(target=one, args=(i, c, s)) for i, (c, s) in enumerate(asks)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(results) == 100
    assert set(r for r in results if isinstance(r, str)) <= {"not_enough"}
    con = db.connect()
    per = con.execute("SELECT m.id, m.gpus, COALESCE(SUM(p.gpus), 0) used FROM machines m"
                      " LEFT JOIN placements p ON p.machine_id = m.id GROUP BY m.id").fetchall()
    con.close()
    assert all(r["used"] <= r["gpus"] for r in per)                     # no machine holds more than it has
    assert sum(r["used"] for r in per) == sum(r for r in results if isinstance(r, int)) <= 48
    assert all(c["free"] >= 0 for row in client.get("/capacity", headers=DESK).json()["rows"] for c in row["periods"])


def world(client):
    """Two partners on one machine type, plus a seller's deal, all for test customers."""
    send(client, book(Inventory=[["Test site", "H100", 2, 8]]))
    a = client.post("/partners", headers=DESK, json={"name": "Partner Alpha", "allocations": [{"chip": "H100", "max_gpus": 4}]}).json()
    b = client.post("/partners", headers=DESK, json={"name": "Partner Bravo", "allocations": [{"chip": "H100", "max_gpus": 4}]}).json()
    pa, pb = {"X-Partner-Token": a["token"]}, {"X-Partner-Token": b["token"]}
    client.post("/deals", headers=pa, json={"end_customer": "Alpha Customer", "chip": "H100", "count": 1, "periods": 2})
    client.post("/deals", headers=pb, json={"end_customer": "Bravo Secret Customer", "chip": "H100", "count": 2, "periods": 2})
    client.post("/deals", headers=DESK, json={"end_customer": "Bravo Secret Customer", "seller_name": "Seller Secret",
                                              "chip": "H100", "count": 1, "periods": 2})
    client.post("/profiles", headers=pb, json={"name": "Bravo Secret Product", "model_id": "llama3.2:1b"})
    return a, b, pa


def every_route():
    for path, methods in app.openapi()["paths"].items():
        for method in methods:
            yield method.upper(), path


def test_no_route_shows_a_partner_anything_of_another_partner(client):
    a, b, pa = world(client)
    secrets_of_others = ["Partner Bravo", "Bravo Secret Customer", "Seller Secret", "Bravo Secret Product", b["token"]]
    checked = 0
    for method, path in every_route():
        for fill in ("1", "2", "3", b["token"]):
            url = (path.replace("{token}", b["token"] if fill == b["token"] else a["token"])
                   .replace("{partner_id}", "2").replace("{deal_id}", fill).replace("{action}", "approve")
                   .replace("{machine_id}", "1").replace("{job_id}", "1"))
            r = client.request(method, url, headers=pa, json={"prompt": "x", "chip": "H100", "count": 1, "periods": 2})
            text = r.text
            leaked = [s for s in secrets_of_others if s in text and s not in url]     # an echo of the URL is not a leak
            assert not leaked, f"{method} {url} showed {leaked}"
            checked += 1
    assert checked > 100
    # and the desk-only routes refuse a partner outright
    for method, url in [("GET", "/capacity"), ("GET", "/machines"), ("GET", "/partners"), ("GET", "/events"),
                        ("GET", "/plan"), ("GET", "/join-info"), ("POST", "/deals/2/approve"), ("POST", "/import"),
                        ("PUT", "/partners/2/allocations"), ("PUT", "/machines/1/price")]:
        assert client.request(method, url, headers=pa, json={}).status_code == 401, url


def test_every_route_answers_in_under_a_second(client):
    world(client)
    slow = []
    for method, path in every_route():
        if path in ("/deals/{deal_id}/try",):        # waits for a machine on purpose, up to TRY_TIMEOUT_S
            continue
        url = (path.replace("{token}", "x").replace("{partner_id}", "1").replace("{deal_id}", "1")
               .replace("{action}", "extend").replace("{machine_id}", "1").replace("{job_id}", "1"))
        t = time.perf_counter()
        TestClient(app).request(method, url, headers=DESK, json={"chip": "H100", "count": 1, "periods": 2})
        took = time.perf_counter() - t
        if took > 1:
            slow.append((method, path, round(took, 2)))
    assert not slow, slow
