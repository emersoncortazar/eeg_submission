"""Price, machine and prompt boundaries once a renter accepts a quote."""
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import timedelta

import pytest

from api import db, settings
from api.agents import rent
from api.common import iso, now, parse
from .conftest import DESK
from .test_dispatch import finish, join, take

MODEL = "llama3.2:1b"
ASK = {"kind": "answer", "model_id": MODEL, "feel": "any"}
JOB = {"kind": "answer", "prompt": "private prompt"}
TRAIN = {"kind": "train", "seconds": 5}


def a_machine(client, name="Machine", rate=0.30):
    agent = join(client, name, MODEL, 25)
    with closing(db.connect()) as con:
        mid = con.execute("SELECT id FROM machines WHERE reported_name = ?", (name,)).fetchone()["id"]
    assert client.put(f"/machines/{mid}/price", headers=DESK, json={"price_per_hour": rate}).is_success
    return agent


def quote(client, request=ASK):
    reply = client.post("/rent/quote", headers=DESK, json=request)
    assert reply.is_success, reply.text
    return reply.json()["best"]["quote"]


def book(client, job=JOB):
    terms = quote(client, TRAIN if job["kind"] == "train" else ASK)
    reply = client.post("/rent/start", headers=DESK, json={**job, "quote": terms})
    assert reply.is_success, reply.text
    return reply.json()


def test_preview_takes_no_machine_and_start_never_falls_back_to_unquoted(client, monkeypatch):
    agent = a_machine(client)
    monkeypatch.setattr(settings, "OPEN_RENT", False)
    assert client.post("/rent/quote", json=ASK).status_code == 401
    terms = quote(client)
    assert client.post("/rent/start", json={**JOB, "quote": terms}).status_code == 401
    monkeypatch.setattr(settings, "OPEN_RENT", True)
    assert client.post("/rent/quote", json=ASK).is_success
    for route in ("/rent", "/rent/start"):
        for bad in (None, [], {}):
            assert client.post(route, json={**JOB, "quote": bad}).status_code == 400
    assert client.post("/rent/start", json=JOB).status_code == 400
    assert client.post("/rent/start", json={**JOB, "prompt": " ", "quote": terms}).status_code == 400
    with closing(db.connect()) as con:
        for table in ("jobs", "placements", "rentals"):
            assert not con.execute(f"SELECT 1 FROM {table}").fetchone()
    assert take(client, agent) is None
    got = client.post("/rent", json={**JOB, "quote": terms}).json()
    assert got["quote"]["price_per_hour"] == terms["price_per_hour"]


def test_two_buyers_contending_for_one_lease_only_enqueue_one_job(client):
    a_machine(client)
    body = {**JOB, "quote": quote(client)}
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: client.post("/rent/start", headers=DESK, json=body), range(2)))
    assert sorted(r.status_code for r in results) == [200, 409]
    with closing(db.connect()) as con:
        for table in ("jobs", "placements", "rentals"):
            assert con.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0] == 1


def test_quoted_session_pins_rate_and_model_including_follow_ups(client):
    agent = a_machine(client)
    other = "qwen2.5:0.5b"
    with closing(db.connect()) as con:
        con.execute("UPDATE machines SET models_available = ?", ('["llama3.2:1b","qwen2.5:0.5b"]',))
    client.post("/measurements", headers=agent, json={"model_id": other, "ms_per_token": 10, "batch": 1})
    r = book(client)
    url = f"/rent/{r['token']}"
    first = take(client, agent)
    assert first["model_id"] == MODEL and first["prompt"] == JOB["prompt"]
    finish(client, agent, first, reply="private reply")
    assert client.put("/machines/1/price", headers=DESK, json={"price_per_hour": 0.75}).is_success
    assert client.post(url + "/jobs", json=TRAIN).json()["code"] == "quote_kind"
    assert client.post(url + "/jobs", json={**JOB, "model_id": other}).json()["code"] == "quote_model"
    reply = client.post(url + "/jobs", json=JOB)
    assert reply.json()["quote"]["price_per_hour"] == 0.30
    assert take(client, agent)["model_id"] == MODEL
    assert agent["X-Agent-Token"] not in reply.text
    assert "private" not in client.get("/jobs", headers=DESK).text
    assert "private" not in client.post("/rent/quote", headers=DESK, json=ASK).text


@pytest.mark.parametrize("event", ["leaving", "failed", "rejoined"])
def test_disconnected_or_failed_machine_releases_without_replaying_on_a_spare(client, event):
    agent = a_machine(client)
    spare = a_machine(client, "Spare", 0.40)
    r = book(client)
    url = f"/rent/{r['token']}"
    job = take(client, agent)
    if event == "leaving":
        client.post("/agents/heartbeat", headers=agent, json={"status": "leaving"})
    elif event == "failed":
        client.post(f"/agents/jobs/{job['id']}/status", headers=agent, json={"status": "failed"})
    else:
        finish(client, agent, job, reply="finished")
        agent = join(client, "Machine", MODEL, 25)
    assert client.post(url + "/jobs", json=JOB).json()["code"] == "ended"
    with closing(db.connect()) as con:
        assert not con.execute("SELECT 1 FROM placements WHERE kind = 'rental'").fetchone()
    got = client.get(url).json()
    assert got["ended"] and "new quote" in got["note"]
    assert take(client, spare) is None and take(client, agent) is None


def test_training_must_fit_remaining_time_and_can_be_returned(client):
    agent = a_machine(client)
    r = book(client, TRAIN)
    url = f"/rent/{r['token']}"
    job = take(client, agent)
    assert job["kind"] == "train" and job["seconds"] == 5
    finish(client, agent, job, steps_per_s=12)
    assert client.post(url + "/jobs", json=JOB).json()["code"] == "quote_kind"
    with closing(db.connect()) as con:
        con.execute("UPDATE rentals SET ends_at = ?", (iso(now() + timedelta(seconds=20)),))
    assert client.post(url + "/jobs", json={**TRAIN, "seconds": 30}).json()["code"] == "time_left"
    assert client.post(url + "/jobs", json=TRAIN).is_success
    back = client.post(url + "/return").json()
    assert back["ended"] and back["started_at"] <= back["ended_at"] <= back["ends_at"]
    assert take(client, agent) is None
    client.post("/agents/heartbeat", headers=agent, json={"status": "running", "live": {"model": MODEL}})
    machine = client.get(url).json()["machine"]
    assert machine["live"] == {} and machine["running"] is None


@pytest.mark.parametrize("idle", [True, False])
def test_receipt_never_counts_late_polling_time(client, monkeypatch, idle):
    agent = a_machine(client)
    r = book(client)
    assert r["ended_at"] is None
    deadline = r["ends_at"]
    if idle:
        finish(client, agent, take(client, agent), reply="finished")
        with closing(db.connect()) as con:
            stopped = con.execute("SELECT stopped_at FROM jobs").fetchone()[0]
        deadline = min(deadline, iso(parse(stopped) + timedelta(seconds=settings.RENT_IDLE_S)))
    monkeypatch.setattr(rent, "now", lambda: parse(deadline) + timedelta(seconds=10))
    receipt = client.get(f"/rent/{r['token']}").json()
    assert receipt["ended"] and receipt["ended_at"] == deadline
    assert receipt["quote"] == r["quote"]


def test_old_rentals_migrate_without_inventing_a_price():
    with closing(sqlite3.connect(":memory:")) as con:
        con.row_factory = sqlite3.Row
        con.execute("CREATE TABLE rentals (id INTEGER PRIMARY KEY, token TEXT UNIQUE)")
        con.execute("INSERT INTO rentals (token) VALUES ('original')")
        con.execute("CREATE TABLE machines (id INTEGER PRIMARY KEY)")
        con.execute("INSERT INTO machines DEFAULT VALUES")
        db.migrate(con)
        db.migrate(con)
        assert tuple(con.execute("SELECT token, quote FROM rentals").fetchone()) == ("original", None)
        assert con.execute("SELECT test_after_id FROM machines").fetchone()[0] == 0
