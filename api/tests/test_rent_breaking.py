"""NS4: trying to break "Rent a computer". Every value here is a test input only."""
import threading
from datetime import timedelta

import pytest
from fastapi.testclient import TestClient

from api import db, settings
from api.common import iso, now
from api.main import app
from api.tests.test_dispatch import finish, join, take


@pytest.fixture(autouse=True)
def open_site(monkeypatch):
    monkeypatch.setattr(settings, "OPEN_RENT", True)


def test_two_people_at_once_never_get_the_same_computer(client):
    join(client, "Only", "m", 10.0)
    got = []

    def go():
        got.append(TestClient(app).post("/rent", json={"kind": "answer", "prompt": "q"}))
    ts = [threading.Thread(target=go) for _ in range(8)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    ok = [r for r in got if r.status_code == 200]
    assert len(ok) == 1
    assert all(r.json()["code"] == "none_free" for r in got if r.status_code != 200)


def test_two_tabs_on_one_rental_start_only_one_job(client):
    agent = join(client, "Only", "m", 10.0)
    r = client.post("/rent", json={"kind": "train", "seconds": 10}).json()
    finish(client, agent, take(client, agent), steps_per_s=5.0)
    got = []

    def go():
        got.append(TestClient(app).post(f"/rent/{r['token']}/jobs", json={"kind": "train", "seconds": 10}).status_code)
    ts = [threading.Thread(target=go) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert sorted(got).count(200) == 1


def test_a_machine_closed_mid_job_with_nowhere_to_go_ends_the_rental_plainly(client):
    agent = join(client, "Only", "m", 10.0)
    r = client.post("/rent", json={"kind": "answer", "prompt": "q"}).json()
    take(client, agent)
    client.post("/agents/heartbeat", json={"status": "leaving"}, headers=agent)
    after = client.get(f"/rent/{r['token']}").json()
    assert after["ended"] and "left" in after["note"]
    assert after["jobs"][0]["status"] in ("stopped", "failed")


def test_time_running_out_mid_job_stops_it_and_a_late_answer_is_not_kept(client):
    agent = join(client, "Only", "m", 10.0)
    r = client.post("/rent", json={"kind": "answer", "prompt": "q"}).json()
    job = take(client, agent)
    con = db.connect()
    con.execute("UPDATE rentals SET ends_at = ?", (iso(now() - timedelta(seconds=1)),))
    con.close()
    after = client.get(f"/rent/{r['token']}").json()
    assert after["ended"] and after["note"] == "Your time is up."
    late = client.post(f"/agents/jobs/{job['id']}/status", json={"status": "stopped", "reply": "late"}, headers=agent)
    assert late.status_code < 500
    assert client.get(f"/rent/{r['token']}").json()["jobs"][0]["reply"] != "late"   # the time was over
    assert client.post(f"/rent/{r['token']}/jobs", json={"kind": "answer", "prompt": "q"}).json()["code"] == "ended"
    assert client.post("/rent", json={"kind": "answer", "prompt": "next person"}).status_code == 200   # free again


def test_very_long_or_odd_text(client):
    agent = join(client, "Only", "m", 10.0)
    r = client.post("/rent", json={"kind": "answer", "prompt": "x" * 1_000_000})
    assert r.status_code == 200 and len(take(client, agent)["prompt"]) == 2000
    client.post(f"/rent/{r.json()['token']}/return")
    for bad in ({"kind": "answer", "prompt": "   "}, {"kind": "answer", "prompt": None}, {"kind": "answer"},
                {"kind": "train", "seconds": 10.5}, {"kind": "train", "seconds": True}, {"kind": "train", "seconds": 10**12},
                {"kind": ["answer"]}, {"kind": "serve"}, {}):
        res = client.post("/rent", json=bad)
        assert 400 <= res.status_code < 500, (bad, res.status_code)
        assert res.json().get("error"), bad
    assert client.post("/rent", json={"kind": "answer", "prompt": "q"}).status_code == 200   # nothing was left held


def test_a_prompt_that_is_not_text_is_refused(client):
    join(client, "Only", "m", 10.0)
    for bad in ({"kind": "answer", "prompt": ["a", "b"]}, {"kind": "answer", "prompt": {"a": 1}}, {"kind": "answer", "prompt": 5}):
        res = client.post("/rent", json=bad)
        assert res.status_code == 400 and res.json()["code"] == "no_prompt", bad


def test_unknown_or_ended_rental_tokens(client):
    assert client.get("/rent/nope").json()["code"] == "no_rental"
    assert client.post("/rent/nope/return").json()["code"] == "no_rental"
    assert client.post("/rent/nope/jobs", json={"kind": "train", "seconds": 10}).json()["code"] == "no_rental"
    join(client, "Only", "m", 10.0)
    r = client.post("/rent", json={"kind": "answer", "prompt": "q"}).json()
    assert client.post(f"/rent/{r['token']}/return").json()["ended"]
    assert client.post(f"/rent/{r['token']}/return").json()["ended"]       # returning twice is fine
