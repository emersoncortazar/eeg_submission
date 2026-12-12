"""What a machine says about itself: its specs once, and how hard it is working with each heartbeat."""
import pytest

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


def test_an_open_site_can_be_looked_at_but_not_acted_on(client, monkeypatch):
    from api import settings
    from api.tests.conftest import DESK as desk
    looks = ["/machines", "/jobs", "/recommend", "/capacity", "/plan"]
    assert all(client.get(p).status_code == 401 for p in looks)
    monkeypatch.setattr(settings, "OPEN_VIEW", True)
    assert all(client.get(p).status_code == 200 for p in looks)
    assert client.post("/jobs", json={"kind": "answer", "prompt": "hi"}).status_code == 401
    for path in ("/partners", "/deals", "/join-info"):
        assert client.get(path).status_code == 401
    mid, _ = join(client)
    assert client.post(f"/machines/{mid}/train", json={"seconds": 30}).status_code == 401
    client.post("/partners", json={"name": "Secret Partner", "kind": "integrator", "allocations": [{"chip": f"m{mid}", "max_gpus": 1}]}, headers=desk)
    client.post("/deals", json={"end_customer": "Secret Customer", "chip": f"m{mid}", "count": 1, "shape": 1, "periods": 1,
                                "seller_name": "Secret Seller"}, headers=desk)
    assert "Secret" in client.get("/plan", headers=desk).text
    assert not any("Secret" in client.get(p).text for p in looks)


def test_llama_answers_in_the_same_shape_as_ollama(monkeypatch, tmp_path):
    """Timings in the shape llama.cpp's server documents. Test inputs only."""
    model = tmp_path / "m.gguf"
    model.write_bytes(b"x")
    llama = agent_mod.Llama(str(model), str(model), "qwen2.5:0.5b")
    assert llama.downloaded() == {"qwen2.5:0.5b": 1}
    assert agent_mod.Llama(str(model), str(model), "not-on-the-list").downloaded() == {}
    monkeypatch.setattr(llama, "load", lambda m: None)
    monkeypatch.setattr(agent_mod, "http", lambda *a, **k: {"choices": [{"message": {"content": "hi"}}], "timings": {
        "prompt_n": 10, "prompt_ms": 100.0, "predicted_n": 20, "predicted_ms": 400.0}})
    reply = llama.generate("qwen2.5:0.5b", "q", 20)
    s = agent_mod.speed(reply)
    assert reply["response"] == "hi" and s["tokens_per_s"] == pytest.approx(50) and s["first_token_s"] == pytest.approx(0.1)


@pytest.mark.parametrize("gpu, right, ends_on", [(True, {"gpu", "processor"}, "gpu"), (True, {"processor"}, "processor"),
                                                 (False, {"processor"}, "processor"), (True, set(), None)])
def test_a_graphics_chip_that_answers_wrong_is_not_used(monkeypatch, gpu, right, ends_on):
    llama, now = agent_mod.Llama("p", "f", "qwen2.5:0.5b"), []
    monkeypatch.setattr(llama, "has_gpu", lambda: gpu)
    monkeypatch.setattr(llama, "start", now.append)
    monkeypatch.setattr(llama, "ask", lambda *_: {"response": "Paris." if now[-1] in right else "sw.sw gem"})
    if ends_on is None:
        with pytest.raises(OSError):
            llama.load("qwen2.5:0.5b")
    else:
        llama.load("qwen2.5:0.5b")
    assert llama.runs_on("qwen2.5:0.5b") == ends_on
