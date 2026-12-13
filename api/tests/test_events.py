"""The live update feed (C38) and shapes (C7). Every value is a test input in a throwaway database."""
from .conftest import DESK
from .test_import import book, send


def event(client, kind, **payload):
    return client.post("/events", json={"kind": kind, "payload": payload}, headers=DESK)


def free_now(client):
    return sum(r["periods"][0]["free"] for r in client.get("/capacity", headers=DESK).json()["rows"])


def test_arrivals_contracts_and_machines_change_the_counts(client):
    assert client.get("/events", headers=DESK).json()["latest"] == 0
    r = event(client, "machines_arrived", site="Test site", chip="h100", count=16)
    assert r.status_code == 200 and r.json()["text"] == "16 H100 arrived at Test site"
    assert free_now(client) == 16
    r = event(client, "contract_started", customer="Test customer", site="Test site", chip="H100", count=10,
              start="2020-01-01", end="2099-01-01")
    assert r.status_code == 200 and free_now(client) == 6
    contract = client.get("/events", headers=DESK).json()["events"][0]
    assert contract["kind"] == "contract_started"
    assert event(client, "contract_started", customer="Other", site="Test site", chip="H100", count=7,
                 start="2020-01-01", end="2099-01-01").status_code == 409
    assert event(client, "contract_ended", contract_id=1).status_code == 200
    assert free_now(client) == 16
    mid = client.get("/machines", headers=DESK).json()["machines"][0]["id"]
    event(client, "machine_down", machine_id=mid)
    assert free_now(client) == 8
    event(client, "machine_up", machine_id=mid)
    assert free_now(client) == 16
    feed = client.get("/events?since=2", headers=DESK).json()
    assert feed["latest"] == 5 and [e["id"] for e in feed["events"]] == [5, 4, 3]


def test_bad_events_are_refused_in_plain_words(client):
    assert event(client, "meteor").json()["code"] == "bad_kind"
    r = event(client, "machines_arrived", site="Test site", chip="NOPE", count=8)
    assert r.json()["error"] == "The update was not recorded: chip 'NOPE' is not a chip this tool knows."
    assert event(client, "contract_ended", contract_id=99).status_code == 404
    reg = client.post("/agents/register", json={"name": "Test machine", "join_code": "test-join"}).json()
    assert event(client, "machine_down", machine_id=reg["machine_id"]).json()["code"] == "joined_machine"
    assert client.post("/events", json={"kind": "machine_up", "payload": {}}).status_code == 401
    assert client.get("/events", headers=DESK).json()["latest"] == 0      # nothing recorded


def test_shape_counts_only_whole_groups_on_one_machine(client):
    send(client, book(Inventory=[["Test site", "H100", 2, 8]]))
    client.post("/deals", headers=DESK, json={"end_customer": "Test customer", "seller_name": "Test seller",
                                              "chip": "H100", "count": 6, "periods": 2})
    # one machine has 2 free, the other 8
    by = {s: client.get(f"/allocable?shape={s}", headers=DESK).json()["chips"][0]["can_offer"] for s in (1, 2, 4, 8)}
    assert by == {1: 10, 2: 10, 4: 8, 8: 8}
    assert client.post("/check", headers=DESK, json={"chip": "H100", "count": 16, "shape": 8, "periods": 2}).json()["ok"] is False
    assert client.get("/allocable?shape=3", headers=DESK).json()["code"] == "bad_shape"


def test_the_sweep_releases_expired_holds_and_notes_a_quiet_machine(client):
    from datetime import timedelta

    from api import db
    from api.capacity import events
    from api.common import iso, now
    reg = client.post("/agents/register", json={"name": "Test machine", "join_code": "test-join"}).json()
    client.post("/agents/heartbeat", json={"status": "idle"}, headers={"X-Agent-Token": reg["agent_token"]})
    d = client.post("/deals", headers=DESK, json={"end_customer": "Test customer", "seller_name": "Test seller",
                                                  "chip": f"m{reg['machine_id']}", "count": 1, "periods": 2}).json()
    events._seen.clear()
    events.sweep_once()                                   # learns the machine is up
    con = db.connect()
    con.execute("UPDATE holds SET expires_at = ?", (iso(now() - timedelta(minutes=1)),))
    con.execute("UPDATE machines SET last_seen = ?", (iso(now() - timedelta(seconds=30)),))
    con.close()
    events.sweep_once()                                   # nothing read in between
    con = db.connect()
    assert con.execute("SELECT status FROM deals WHERE id = ?", (d["deal_id"],)).fetchone()["status"] == "expired"
    con.close()
    feed = client.get("/events", headers=DESK).json()["events"]
    assert feed[0]["kind"] == "machine_down" and feed[0]["text"] == "Test machine went quiet and is down"


def test_fragmented_counts_free_gpus_a_whole_machine_request_cannot_use(client):
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    client.post("/deals", headers=DESK, json={"end_customer": "Test customer", "seller_name": "Test seller",
                                              "chip": "H100", "count": 3, "periods": 2})
    cell = client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]
    assert (cell["free"], cell["fragmented"]) == (5, 5)
    reg = client.post("/agents/register", json={"name": "Test machine", "join_code": "test-join", "models_available": ["x"]}).json()
    client.post("/agents/heartbeat", json={"status": "idle"}, headers={"X-Agent-Token": reg["agent_token"]})
    machine = [r for r in client.get("/capacity", headers=DESK).json()["rows"] if r["chip"] != "H100"][0]
    assert machine["periods"][0]["fragmented"] == 0


def test_a_partner_pool_keeps_a_share_for_sellers(client, monkeypatch):
    from api import settings
    monkeypatch.setattr(settings, "PARTNER_POOL_PERCENT", 25.0)
    send(client, book(Inventory=[["Test site", "H100", 2, 8]]))                                       # 16 GPUs
    p = client.post("/partners", headers=DESK, json={"name": "Test partner", "allocations": [{"chip": "H100", "max_gpus": 16}]}).json()
    pt = {"X-Partner-Token": p["token"]}
    assert client.get("/allocable", headers=pt).json()["chips"][0]["can_offer"] == 4
    assert client.post("/deals", headers=pt, json={"end_customer": "A", "chip": "H100", "count": 4, "periods": 2}).status_code == 200
    r = client.post("/deals", headers=pt, json={"end_customer": "B", "chip": "H100", "count": 1, "periods": 2})
    assert (r.status_code, r.json()["code"]) == (409, "pool")
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 12             # the sellers' share
