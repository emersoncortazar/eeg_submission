"""The server on an empty database, then the path of one deal on one machine."""
from datetime import timedelta

from api import db
from api.common import iso, now

from .conftest import DESK


def test_empty_database_answers_everywhere(client):
    assert client.get("/status").json()["machines_connected"] == 0
    assert client.get("/machines", headers=DESK).json()["machines"] == []
    assert client.get("/capacity", headers=DESK).json()["rows"] == []
    assert client.get("/partners", headers=DESK).json()["partners"] == []
    assert client.get("/deals", headers=DESK).json()["deals"] == []
    assert client.get("/allocable", headers=DESK).json()["chips"] == []
    plan = client.get("/plan", headers=DESK).json()
    assert plan["chips"] == [] and plan["push"] == [] and plan["by_partner"] == []
    assert client.get("/measurements").json() == {"measurements": [], "per_chip": []}
    assert client.get("/calibration").json() == {"chips": []}


def test_only_published_chips_are_loaded(client):
    chips = client.get("/chips").json()["chips"]
    assert {c["id"] for c in chips} == {"T4", "L4", "L40S", "RTXPRO6000", "A100", "A100-80", "H100", "H200", "B200"}
    assert next(c for c in chips if c["id"] == "B200")["price_per_hour"] == 9.86     # lightning.ai/pricing, for each GPU in a machine of 8


def test_desk_needs_the_passcode_and_partner_needs_a_link(client):
    assert client.get("/partners").status_code == 401
    assert client.get("/deals", headers={"X-Partner-Token": "nope"}).json()["code"] == "bad_link"
    assert client.post("/match", json={}, headers={"X-Partner-Token": "nope"}).status_code == 401


def test_unbuilt_routes_say_so(client):
    assert client.get("/price-to-win", headers=DESK).json()["code"] == "not_built"


def join(client, name="Test machine"):
    r = client.post("/agents/register", json={"name": name, "join_code": "test-join", "os": "TestOS", "chip": "Test chip", "memory_gb": 16.0,
                                              "has_nvidia": False, "models_available": []}).json()
    return r["machine_id"], {"X-Agent-Token": r["agent_token"]}


def test_machine_joins_beats_and_drops_off(client):
    mid, agent = join(client)
    assert client.post("/agents/heartbeat", json={"status": "idle"}, headers=agent).json() == {"ok": True}
    m = client.get("/machines", headers=DESK).json()["machines"][0]
    assert (m["name"], m["chip"], m["memory_gb"], m["up"]) == ("Test machine", "Test chip", 16.0, True)
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["free"] == 1

    con = db.connect()       # no heartbeat for more than 20 seconds
    con.execute("UPDATE machines SET last_seen = ?", (iso(now() - timedelta(seconds=30)),))
    con.close()
    assert client.get("/machines", headers=DESK).json()["machines"][0]["up"] is False
    assert client.get("/status").json()["machines_connected"] == 0
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["free"] == 0

    again, _ = join(client)                                   # the same machine coming back keeps its row
    assert again == mid and len(client.get("/machines", headers=DESK).json()["machines"]) == 1
    assert client.post("/agents/heartbeat", json={"status": "idle"}, headers={"X-Agent-Token": "old"}).status_code == 401


def test_one_deal_from_register_to_decline(client):
    mid, _ = join(client)
    chip = f"m{mid}"
    a = client.post("/partners", json={"name": "A", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    b = client.post("/partners", json={"name": "B", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    c = client.post("/partners", json={"name": "C", "allocations": []}, headers=DESK).json()
    ha, hb, hc = ({"X-Partner-Token": p["token"]} for p in (a, b, c))
    deal = {"end_customer": "Acme Inc.", "chip": chip, "count": 1, "shape": 1, "periods": 2}

    assert client.get("/allocable?periods=2", headers=ha).json()["chips"][0]["can_offer"] == 1
    assert client.post("/deals", json=deal, headers=hc).json()["code"] == "allocation"      # not theirs to sell
    made = client.post("/deals", json=deal, headers=ha).json()
    assert made["status"] == "requested" and made["hold"]["site"] == "Test machine"

    refused = client.post("/deals", json={**deal, "end_customer": "Other"}, headers=hb)     # the machine is held
    assert refused.status_code == 409 and refused.json()["code"] == "not_enough" and refused.json()["earliest"]
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["held"] == 1

    # A partner sees only their own deals, and never who else is involved.
    assert [d["id"] for d in client.get("/deals", headers=ha).json()["deals"]] == [made["deal_id"]]
    assert client.get("/deals", headers=hb).json()["deals"] == []
    assert "partner" not in client.get("/deals", headers=ha).json()["deals"][0]

    plan = client.get("/plan", headers=DESK).json()            # held in full, half a chance of falling through
    assert plan["chips"][0]["periods"][0]["expected_free"] == 0.5 and plan["by_partner"][0]["partner"] == "A"

    assert client.post(f"/deals/{made['deal_id']}/approve", headers=DESK).json()["status"] == "approved"
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["sold"] == 1
    assert client.post(f"/deals/{made['deal_id']}/decline", headers=DESK).json()["status"] == "declined"
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["free"] == 1
    assert client.post("/deals", json={**deal, "end_customer": "Other"}, headers=hb).status_code == 200


def test_a_hold_expires(client):
    mid, _ = join(client)
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": f"m{mid}", "max_gpus": 1}]}, headers=DESK).json()
    h = {"X-Partner-Token": p["token"]}
    client.post("/deals", json={"end_customer": "Acme", "chip": f"m{mid}", "count": 1, "periods": 1}, headers=h)
    con = db.connect()
    con.execute("UPDATE holds SET expires_at = ?", (iso(now() - timedelta(minutes=1)),))
    con.close()
    assert client.get("/deals", headers=h).json()["deals"][0]["status"] == "expired"
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["free"] == 1


def test_same_customer_from_two_parties_is_a_conflict(client):
    m1, _ = join(client, "One")
    m2, _ = join(client, "Two")
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": f"m{m1}", "max_gpus": 1}]}, headers=DESK).json()
    client.post("/deals", json={"end_customer": "Acme, Inc.", "chip": f"m{m1}", "count": 1, "periods": 1},
                headers={"X-Partner-Token": p["token"]})
    r = client.post("/deals", json={"end_customer": "ACME", "chip": f"m{m2}", "count": 1, "periods": 1,
                                    "seller_name": "A seller"}, headers=DESK).json()
    assert "already registered" in r["message"]
    desk = client.get("/deals", headers=DESK).json()["deals"]
    assert all(d["conflict"] and d["conflicts_with"] for d in desk)


def test_a_machine_reports_only_its_own_measurements(client):
    mid, agent = join(client)
    body = {"chip_id": "H200", "model_id": "some-model", "input_tokens": 50, "output_tokens": 100, "batch": 1,
            "ms_per_token": 30.0, "source": "published"}
    assert client.post("/measurements", json=body, headers=agent).json() == {"ok": True}
    row = client.get("/measurements").json()["measurements"][0]
    assert (row["chip_id"], row["source"]) == (f"m{mid}", "measured")
    assert client.post("/measurements", json=body, headers=DESK).json()["code"] == "no_source"


def test_a_machine_needs_the_join_code(client):
    for body in ({"name": "Stranger"}, {"name": "Stranger", "join_code": "wrong"}):
        r = client.post("/agents/register", json=body)
        assert r.status_code == 403 and r.json()["code"] == "bad_join_code"
    assert client.get("/machines", headers=DESK).json()["machines"] == []


def test_a_browser_tab_joins_the_board_but_is_never_offered(client):
    r = client.post("/agents/register", json={"name": "A tab", "join_code": "test-join", "via": "browser",
                                              "chip": "Some GPU", "os": "Browser", "memory_gb": None}).json()
    chip, agent = f"m{r['machine_id']}", {"X-Agent-Token": r["agent_token"]}
    assert client.post("/agents/heartbeat", json={"status": "idle"}, headers=agent).json() == {"ok": True}
    m = client.get("/machines", headers=DESK).json()["machines"][0]
    assert (m["via"], m["up"], m["memory_gb"]) == ("browser", True, None)
    row = client.get("/capacity", headers=DESK).json()["rows"][0]
    assert row["via"] == "browser" and row["up"] is True and row["periods"][0]["free"] == 1    # free for a training task only
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    h = {"X-Partner-Token": p["token"]}
    assert client.get("/allocable", headers=h).json()["chips"][0]["can_offer"] == 0
    assert client.post("/deals", json={"end_customer": "Acme", "chip": chip, "count": 1, "periods": 1}, headers=h).status_code == 409
    assert client.get("/plan", headers=DESK).json()["chips"] == []


def test_only_the_desk_sees_the_join_code(client):
    assert client.get("/join-info").status_code == 401
    assert client.get("/join-info", headers=DESK).json() == {"join_code": "test-join"}


def test_desk_registers_a_deal_for_a_partner_within_its_allocation(client):
    one, _ = join(client, "One")
    two, _ = join(client, "Two")
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": f"m{one}", "max_gpus": 1}]}, headers=DESK).json()
    deal = {"end_customer": "Test customer", "partner_id": p["id"], "chip": f"m{one}", "count": 2, "periods": 2}
    assert client.post("/deals", json=deal, headers=DESK).json()["code"] == "allocation"            # over what A may sell
    assert client.post("/deals", json={**deal, "chip": f"m{two}", "count": 1}, headers=DESK).json()["code"] == "allocation"
    assert client.post("/deals", json={**deal, "partner_id": 999, "count": 1}, headers=DESK).json()["code"] == "no_partner"
    r = client.post("/deals", json={**deal, "count": 1}, headers=DESK)
    assert r.status_code == 200, r.json()
    row = next(d for d in client.get("/deals", headers=DESK).json()["deals"] if d["id"] == r.json()["deal_id"])
    assert (row["partner"], row["seller_name"]) == ("A", None)
    used = client.get("/partners", headers=DESK).json()["partners"][0]["allocations"][0]
    assert (used["max_gpus"], used["used"]) == (1, 1)


def test_desk_removes_finished_deals_and_partners(client):
    mid, _ = join(client)
    chip = f"m{mid}"
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    link = {"X-Partner-Token": p["token"]}
    deal = {"end_customer": "Acme", "chip": chip, "count": 1, "shape": 1, "periods": 2}
    first = client.post("/deals", json=deal, headers=link).json()["deal_id"]

    assert client.delete(f"/deals/{first}").status_code == 401                               # desk only
    assert client.delete(f"/deals/{first}", headers=DESK).json()["code"] == "still_open"     # it holds the machine
    assert client.delete(f"/partners/{p['id']}", headers=DESK).json()["code"] == "still_open"
    assert client.post(f"/deals/{first}/decline", headers=DESK).json()["status"] == "declined"
    assert client.delete(f"/deals/{first}", headers=DESK).json() == {"ok": True}
    assert client.get("/deals", headers=DESK).json()["deals"] == []
    assert client.delete(f"/deals/{first}", headers=DESK).json()["code"] == "no_deal"

    second = client.post("/deals", json={**deal, "end_customer": "Other"}, headers=link).json()["deal_id"]
    client.post(f"/deals/{second}/approve", headers=DESK)
    client.post(f"/deals/{second}/release", headers=DESK)
    assert client.delete(f"/partners/{p['id']}", headers=DESK).json() == {"ok": True}        # takes its finished deal with it
    assert client.get("/partners", headers=DESK).json()["partners"] == []
    assert client.get("/deals", headers=DESK).json()["deals"] == []
    assert client.get("/deals", headers=link).json()["code"] == "bad_link"                   # the link no longer works
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]["free"] == 1
    assert client.delete(f"/partners/{p['id']}", headers=DESK).json()["code"] == "no_partner"


def test_desk_removes_a_machine_that_has_gone(client):
    mid, _ = join(client)
    chip = f"m{mid}"
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    deal = client.post("/deals", json={"end_customer": "Acme", "chip": chip, "count": 1, "shape": 1, "periods": 2},
                       headers={"X-Partner-Token": p["token"]}).json()["deal_id"]
    client.post(f"/deals/{deal}/decline", headers=DESK)

    assert client.delete(f"/machines/{mid}").status_code == 401
    assert client.delete(f"/machines/{mid}", headers=DESK).json()["code"] == "still_connected"
    con = db.connect()       # no heartbeat for more than 20 seconds
    con.execute("UPDATE machines SET last_seen = ?", (iso(now() - timedelta(seconds=30)),))
    con.close()
    assert client.delete(f"/machines/{mid}", headers=DESK).json()["code"] == "has_deals"
    assert client.delete(f"/deals/{deal}", headers=DESK).json() == {"ok": True}
    assert client.delete(f"/machines/{mid}", headers=DESK).json() == {"ok": True}
    assert client.get("/machines", headers=DESK).json()["machines"] == []
    assert client.get("/capacity", headers=DESK).json()["rows"] == []
    assert client.get("/partners", headers=DESK).json()["partners"][0]["allocations"] == []
    assert client.delete(f"/machines/{mid}", headers=DESK).json()["code"] == "no_machine"

