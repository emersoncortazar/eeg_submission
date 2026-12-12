"""What a machine says about itself: its specs once, and how hard it is working with each heartbeat."""
from api.tests.conftest import DESK
from api.tests.test_agent import agent_mod


def join(client, name="One", **more):
    r = client.post("/agents/register", json={"name": name, "join_code": "test-join", "chip": "C", **more}).json()
    return r["machine_id"], {"X-Agent-Token": r["agent_token"]}


def machine(client, mid):
    return next(m for m in client.get("/machines", headers=DESK).json()["machines"] if m["id"] == mid)


def test_specs_and_live_readings_reach_the_desk(client):
    mid, agent = join(client, specs={"processor": "P", "cores": 8, "graphics": None, "other": "x"})
    client.post("/agents/heartbeat", headers=agent, json={"status": "training", "live": {
        "processor_pct": 41.5, "steps_per_s": 300, "seconds_done": 4, "seconds_total": 30}})
    m = machine(client, mid)
    assert m["specs"] == {"processor": "P", "cores": 8}
    assert m["live"] == {"processor_pct": 41.5, "steps_per_s": 300, "seconds_done": 4, "seconds_total": 30}


def test_a_browsers_memory_estimate_never_becomes_the_memory(client):
    mid, _ = join(client, via="browser", memory_gb=None, specs={"memory_about_gb": 8, "cores": float("1e9")})
    m = machine(client, mid)
    assert m["specs"] == {"memory_about_gb": 8} and m["memory_gb"] is None


def test_impossible_readings_are_dropped_and_old_agents_still_work(client):
    mid, agent = join(client)
    client.post("/agents/heartbeat", headers=agent, json={"status": "idle", "live": {
        "processor_pct": 400, "memory_pct": "half", "gpu_pct": -1, "command": "x", "gpu_temp_c": True}})
    assert machine(client, mid)["live"] == {}
    assert client.post("/agents/heartbeat", headers=agent, json={"status": "idle"}).json() == {"ok": True}
    assert machine(client, mid)["specs"] == {}


def test_a_machine_that_left_shows_no_live_readings(client):
    mid, agent = join(client)
    client.post("/agents/heartbeat", headers=agent, json={"status": "leaving", "live": {"processor_pct": 5}})
    assert machine(client, mid)["live"] == {}


def test_tested_speed_is_the_latest_short_request(client):
    mid, agent = join(client)
    for ms, note in ((20, "agent self-test, short request"), (10, "agent self-test, short request"), (50, "agent self-test, long request")):
        r = client.post("/measurements", headers=agent, json={"model_id": "m", "input_tokens": 9, "output_tokens": 9, "batch": 1,
                        "ms_per_token": ms, "first_token_s": 0.1, "requests_per_s": 1, "source": "measured", "source_note": note})
        assert r.status_code == 200
    assert machine(client, mid)["tested"] == {"m": 100.0}


def test_training_reports_its_speed_as_it_goes():
    told = []
    agent_mod.train_task(2.2, progress=told.append)
    assert len(told) >= 1
    assert told[0]["steps_per_s"] > 0 and told[0]["seconds_total"] == 2.2


def test_readings_from_this_machine_are_possible_values():
    gauge = agent_mod.Gauge()
    agent_mod.train_task(0.3)
    got = gauge.read()
    assert all(0 <= v <= 100 for v in got.values())


def test_a_slow_server_does_not_slow_the_training(monkeypatch):
    """The agent asks the server whether to stop while it trains. That must never hold up the task itself."""
    import time
    agent = agent_mod.Agent("http://unused", {}, None, say=lambda *_: None)
    reports = []
    monkeypatch.setattr(agent, "report", lambda job, status, **more: reports.append((status, more)))

    def slow(method, path, body=None):
        time.sleep(1.5)
        return {"job": None}
    monkeypatch.setattr(agent, "call", slow)
    alone = agent_mod.train_task(2)["steps_per_s"]
    agent.train(1, 3)
    status, more = reports[-1]
    assert status == "stopped" and more["steps_per_s"] > alone / 2


def test_a_wrong_join_code_ends_the_agent_so_the_script_can_ask_again(monkeypatch):
    import io
    import urllib.error

    def refuse(method, url, body=None, headers=None, timeout=10):
        if url.endswith("/agents/register"):
            raise urllib.error.HTTPError(url, 403, "no", {}, io.BytesIO())
        raise OSError("nothing here")
    monkeypatch.setattr(agent_mod, "http", refuse)
    monkeypatch.setattr("sys.argv", ["agent.py", "--server", "http://unused", "--name", "X", "--code", "wrong"])
    monkeypatch.setattr(agent_mod.signal, "signal", lambda *_: None)
    assert agent_mod.main() == 3
