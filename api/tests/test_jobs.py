"""Sacha's part: the job queue, the buffer rule, alternatives, the race test and privacy (plan section 7.6).
Every name below is a test input in a throwaway database. None of it appears in the product."""
import threading
from datetime import timedelta

from fastapi.testclient import TestClient

from api import db, settings
from api.capacity import routes as capacity
from api.common import Fail, iso, now
from api.main import app

from .conftest import DESK

MODEL = "llama3.2:1b"


def join(client, name="Test machine", models=(MODEL,)):
    r = client.post("/agents/register", json={"name": name, "join_code": "test-join", "os": "TestOS", "chip": "Test chip", "memory_gb": 16.0,
                                              "has_nvidia": False, "models_available": list(models)}).json()
    agent = {"X-Agent-Token": r["agent_token"]}
    client.post("/agents/heartbeat", json={"status": "idle"}, headers=agent)
    return r["machine_id"], f"m{r['machine_id']}", agent


def deal(client, chip, model=MODEL, customer="Test customer", headers=DESK, **more):
    body = {"end_customer": customer, "chip": chip, "count": 1, "periods": 2, "model_id": model, **more}
    if headers is DESK:
        body.setdefault("seller_name", "Test seller")
    return client.post("/deals", json=body, headers=headers)


def test_approve_starts_the_model_once_and_decline_stops_it_once(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}     # nothing before approval
    client.post(f"/deals/{d}/approve", headers=DESK)
    job = client.get("/agents/jobs/next", headers=agent).json()["job"]
    assert job == {"id": job["id"], "kind": "serve", "model_id": MODEL}
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}     # handed out once
    for s in ("loading", "running"):
        assert client.post(f"/agents/jobs/{job['id']}/status", json={"status": s}, headers=agent).json() == {"ok": True}
    seen = client.get("/deals", headers=DESK).json()["deals"][0]
    assert seen["model_id"] == MODEL and seen["job"]["status"] == "running"

    client.post(f"/deals/{d}/decline", headers=DESK)
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": {"id": job["id"], "kind": "stop"}}
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}
    client.post(f"/agents/jobs/{job['id']}/status", json={"status": "stopped"}, headers=agent)
    assert client.get("/deals", headers=DESK).json()["deals"][0]["job"]["status"] == "stopped"


def test_release_frees_the_machine_and_stops_the_model(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    client.post(f"/deals/{d}/approve", headers=DESK)
    job = client.get("/agents/jobs/next", headers=agent).json()["job"]
    client.post(f"/agents/jobs/{job['id']}/status", json={"status": "running"}, headers=agent)
    assert deal(client, chip, customer="Other customer").status_code == 409
    assert client.post(f"/deals/{d}/release", headers=DESK).json()["status"] == "released"
    assert client.get("/agents/jobs/next", headers=agent).json()["job"]["kind"] == "stop"
    assert deal(client, chip, customer="Other customer").status_code == 200


def test_a_stop_before_the_agent_picked_up_the_job_needs_no_stop(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    client.post(f"/deals/{d}/approve", headers=DESK)
    client.post(f"/deals/{d}/release", headers=DESK)
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}


def test_try_it_sends_the_question_and_returns_the_answer(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    assert client.post(f"/deals/{d}/try", json={"prompt": "Hi"}, headers=DESK).json()["code"] == "not_running"
    client.post(f"/deals/{d}/approve", headers=DESK)
    serve = client.get("/agents/jobs/next", headers=agent).json()["job"]
    client.post(f"/agents/jobs/{serve['id']}/status", json={"status": "running"}, headers=agent)

    def stand_in_agent():          # answers the one question, the way tools/agent.py does
        other = TestClient(app)
        for _ in range(200):
            job = other.get("/agents/jobs/next", headers=agent).json()["job"]
            if job:
                assert job["kind"] == "try" and job["prompt"] == "Hi" and job["model_id"] == MODEL
                other.post(f"/agents/jobs/{job['id']}/status", headers=agent,
                           json={"status": "stopped", "reply": "Hello.", "tokens_per_s": 21.5})
                return
            threading.Event().wait(0.05)

    t = threading.Thread(target=stand_in_agent)
    t.start()
    r = client.post(f"/deals/{d}/try", json={"prompt": "Hi"}, headers=DESK).json()
    t.join()
    assert r == {"deal_id": d, "model_id": MODEL, "reply": "Hello.",
                 "tokens_per_s": {"value": 21.5, "tag": "measured"}}


def test_a_machine_that_goes_quiet_fails_its_job(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    client.post(f"/deals/{d}/approve", headers=DESK)
    client.get("/agents/jobs/next", headers=agent)
    con = db.connect()
    con.execute("UPDATE machines SET last_seen = ?", (iso(now() - timedelta(seconds=30)),))
    con.close()
    job = client.get("/deals", headers=DESK).json()["deals"][0]["job"]
    assert (job["status"], job["note"]) == ("failed", "machine went offline")


def test_model_must_be_one_the_machine_has(client):
    _, chip, _ = join(client)
    r = deal(client, chip, model="some-model-it-does-not-have")
    assert (r.status_code, r.json()["code"]) == (400, "no_model")


def test_old_database_file_gets_the_new_columns(client, tmp_path, monkeypatch):
    import sqlite3
    path = tmp_path / "old.db"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE machines (id INTEGER PRIMARY KEY, agent_token TEXT, status TEXT)")
    con.execute("CREATE TABLE jobs (id INTEGER PRIMARY KEY, deal_id INTEGER, status TEXT)")
    con.execute("CREATE TABLE deals (id INTEGER PRIMARY KEY, status TEXT)")
    con.execute("INSERT INTO deals (status) VALUES ('approved')")
    con.commit()
    con.close()
    monkeypatch.setattr(settings, "DATABASE_PATH", str(path))
    db.init()
    con = db.connect()
    assert "model_id" in {r["name"] for r in con.execute("PRAGMA table_info(deals)")}
    assert "has_nvidia" in {r["name"] for r in con.execute("PRAGMA table_info(machines)")}
    assert "stop_state" in {r["name"] for r in con.execute("PRAGMA table_info(jobs)")}
    assert con.execute("SELECT COUNT(*) FROM deals").fetchone()[0] == 1          # rows kept
    con.close()


def test_no_buffer_on_machines_but_a_buffer_on_other_machines(client, monkeypatch):
    monkeypatch.setattr(settings, "BUFFER_PERCENT", 2.0)
    assert capacity.buffer_for({"agent_token": "x", "gpus": 1}) == 0
    assert capacity.buffer_for({"agent_token": None, "gpus": 100}) == 2
    assert capacity.buffer_for({"agent_token": None, "gpus": 8}) == 1          # 2% of 8, rounded up
    _, chip, _ = join(client)
    cell = client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]
    assert (cell["buffer"], cell["free"]) == (0, 1)


def test_a_refusal_names_an_alternative(client):
    _, busy, _ = join(client, "First machine")
    _, spare, _ = join(client, "Second machine")
    deal(client, busy)
    r = deal(client, busy, customer="Other customer")
    assert r.status_code == 409 and r.json()["alternative"]["chip"] == spare
    assert "Second machine is free" in r.json()["error"]
    c = client.post("/check", json={"chip": busy, "count": 1, "periods": 2}, headers=DESK).json()
    assert c["ok"] is False and c["alternative"]["chip"] == spare


def test_fifty_registrations_at_once_place_exactly_one(client):
    _, chip, _ = join(client)
    results = []

    def one(i):
        try:
            capacity.register({"end_customer": f"Customer {i}", "seller_name": f"Seller {i}", "chip": chip,
                               "count": 1, "periods": 2}, None)
            results.append("ok")
        except Fail as e:
            results.append(e.body["code"])

    threads = [threading.Thread(target=one, args=(i,)) for i in range(50)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count("ok") == 1 and len(results) == 50
    con = db.connect()
    assert con.execute("SELECT COALESCE(SUM(gpus), 0) FROM placements").fetchone()[0] == 1
    con.close()


def test_a_partner_sees_only_its_own_deals_and_never_the_desk_fields(client):
    _, chip, _ = join(client)
    _, chip2, _ = join(client, "Second machine")
    a = client.post("/partners", headers=DESK, json={"name": "Partner A", "allocations": [{"chip": chip, "max_gpus": 1}]}).json()
    b = client.post("/partners", headers=DESK, json={"name": "Partner B", "allocations": [{"chip": chip2, "max_gpus": 1}]}).json()
    pa, pb = {"X-Partner-Token": a["token"]}, {"X-Partner-Token": b["token"]}
    assert deal(client, chip, customer="Shared customer", headers=pa).status_code == 200
    assert deal(client, chip2, customer="Shared customer", headers=pb).status_code == 200

    mine = client.get("/deals", headers=pa).json()["deals"]
    assert len(mine) == 1 and mine[0]["chip"] == chip
    text = str(mine)
    for hidden in ("Partner B", "partner", "brought_by", "seller_name", "chance", "conflicts_with"):
        assert f"'{hidden}'" not in text
    assert mine[0]["conflict"] is True               # told there is a clash, never with whom

    assert [c["chip"] for c in client.get("/allocable", headers=pa).json()["chips"]] == [chip]
    assert client.post(f"/deals/{mine[0]['id'] + 1}/try", json={"prompt": "x"}, headers=pa).json()["code"] == "no_deal"
    for path in ("/capacity", "/machines", "/partners"):
        assert client.get(path, headers=pa).status_code == 401
    assert client.post(f"/deals/{mine[0]['id']}/approve", headers=pa).status_code == 401


def test_an_agent_that_restarts_loads_the_deal_again(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    client.post(f"/deals/{d}/approve", headers=DESK)
    first = client.get("/agents/jobs/next", headers=agent).json()["job"]
    client.post(f"/agents/jobs/{first['id']}/status", json={"status": "running"}, headers=agent)
    _, _, agent = join(client)                        # same name: the same machine, restarted
    again = client.get("/agents/jobs/next", headers=agent).json()["job"]
    assert again["kind"] == "serve" and again["id"] != first["id"] and again["model_id"] == MODEL
    con = db.connect()
    old = con.execute("SELECT status, note FROM jobs WHERE id = ?", (first["id"],)).fetchone()
    con.close()
    assert (old["status"], old["note"]) == ("failed", "machine restarted")


def test_a_restart_after_release_queues_nothing(client):
    _, chip, agent = join(client)
    d = deal(client, chip).json()["deal_id"]
    client.post(f"/deals/{d}/approve", headers=DESK)
    job = client.get("/agents/jobs/next", headers=agent).json()["job"]
    client.post(f"/agents/jobs/{job['id']}/status", json={"status": "running"}, headers=agent)
    client.post(f"/deals/{d}/release", headers=DESK)
    _, _, agent = join(client)
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}


def test_a_machine_can_say_a_model_did_not_fit(client):
    _, chip, agent = join(client)
    r = client.post("/measurements", headers=agent, json={"model_id": "llama3.2:3b", "ms_per_token": None,
                                                          "source_note": "did not fit"})
    assert r.json() == {"ok": True}
    assert client.post("/measurements", headers=agent, json={"model_id": "x", "ms_per_token": None}).status_code == 400
    got = client.get("/measurements").json()
    assert got["measurements"][0]["ms_per_token"] is None and got["measurements"][0]["chip_id"] == chip
    assert got["per_chip"] == []                                    # not counted as a speed
    assert client.get("/machines", headers=DESK).json()["machines"][0]["measurements"] == 0
