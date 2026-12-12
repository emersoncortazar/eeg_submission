"""Renting: the best free computer is picked, nobody else gets it, jobs run on it, and it goes back."""
from datetime import timedelta

import pytest

from api import db, settings
from api.common import iso, now
from api.tests.conftest import DESK
from api.tests.test_dispatch import finish, join, says, take


@pytest.fixture(autouse=True)
def open_site(monkeypatch):
    monkeypatch.setattr(settings, "OPEN_RENT", True)


def rent(client, **body):
    return client.post("/rent", json=body or {"kind": "answer", "prompt": "q"})


def look(client, r):
    return client.get(f"/rent/{r['token']}").json()


def test_the_best_free_computer_is_rented_and_runs_the_job(client):
    join(client, "Slow", "m", 30.0)
    fast = join(client, "Fast", "m", 10.0)
    r = rent(client).json()
    assert r["machine"]["name"] == "Fast" and "100 tokens a second" in r["reason"]
    assert rent(client).json()["machine"]["name"] == "Slow"              # the best one left
    assert rent(client).json()["code"] == "none_free"
    job = take(client, fast)
    assert job == {"id": r["jobs"][0]["id"], "kind": "answer", "model_id": "m", "prompt": "q"}
    assert client.post(f"/rent/{r['token']}/jobs", json={"kind": "train", "seconds": 10}).json()["code"] == "busy"
    finish(client, fast, job, reply="hello", tokens_per_s=99)
    assert look(client, r)["jobs"][0]["reply"] == "hello"
    client.post(f"/rent/{r['token']}/jobs", json={"kind": "train", "seconds": 10})
    assert take(client, fast)["kind"] == "train"                         # another job, same computer


def test_a_rented_computer_is_taken_everywhere_until_returned(client):
    agent = join(client, "Only", "m", 10.0)
    r = rent(client).json()
    finish(client, agent, take(client, agent), reply="x")
    row = client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]
    assert (row["free"], row["sold"]) == (0, 1)
    waiting = client.post("/jobs", json={"kind": "answer", "prompt": "team"}, headers=DESK).json()["job_ids"][0]
    assert take(client, agent) is None
    back = client.post(f"/rent/{r['token']}/return").json()
    assert back["ended"] and client.post(f"/rent/{r['token']}/jobs", json={"kind": "answer", "prompt": "q"}).json()["code"] == "ended"
    assert take(client, agent)["id"] == waiting


@pytest.mark.parametrize("trouble", ["leaves", "cannot"])
def test_the_rental_moves_to_the_next_best_when_its_computer_fails(client, trouble):
    fast, slow = join(client, "Fast", "big", 10.0), join(client, "Slow", "small", 30.0)
    r = rent(client).json()
    job = take(client, fast)
    if trouble == "leaves":
        client.post("/agents/heartbeat", json={"status": "leaving"}, headers=fast)
    else:
        client.post(f"/agents/jobs/{job['id']}/status", json={"status": "failed", "note": "not a kind of job"}, headers=fast)
    got = look(client, r)
    assert got["machine"]["name"] == "Slow" and "next best" in got["note"]
    again = take(client, slow)
    assert (again["id"], again["model_id"]) == (job["id"], "small")
    finish(client, slow, again, reply="moved")
    assert look(client, r)["jobs"][0]["reply"] == "moved"


def test_it_goes_back_when_time_is_up_or_nothing_runs(client):
    agent = join(client, "Only", "m", 10.0)
    r = rent(client, kind="train", seconds=30).json()
    job = take(client, agent)
    con = db.connect()
    con.execute("UPDATE rentals SET ends_at = ?", (iso(now() - timedelta(seconds=1)),))
    assert look(client, r)["ended"]
    assert take(client, agent) == {"id": job["id"], "kind": "stop"}      # the training still running there is told to stop
    finish(client, agent, job, steps_per_s=5)
    r = rent(client).json()
    finish(client, agent, take(client, agent), reply="x")
    con.execute("UPDATE jobs SET stopped_at = ?", (iso(now() - timedelta(seconds=settings.RENT_IDLE_S + 5)),))
    con.close()
    got = look(client, r)
    assert got["ended"] and "nothing was running" in got["note"]


def test_training_prefers_a_graphics_chip(client):
    join(client, "Agent", "m", 5.0)
    says(client, join(client, "Tab", "m", 50.0, via="browser"), runs_on="gpu")
    assert rent(client, kind="train", seconds=10).json()["machine"]["name"] == "Tab"


def test_what_a_visitor_can_and_cannot_do(client, monkeypatch):
    join(client, "Only", "m", 10.0)
    for body in ({"kind": "shell", "prompt": "x"}, {"kind": "answer", "prompt": " "}, {"kind": "train", "seconds": 9999}):
        assert rent(client, **body).status_code == 400
    rent(client, kind="answer", prompt="private question")
    assert "private question" not in client.get("/jobs", headers=DESK).text        # not shown on the public list
    assert client.get("/rent/wrong").status_code == 404
    monkeypatch.setattr(settings, "OPEN_RENT", False)
    assert rent(client).status_code == 401
