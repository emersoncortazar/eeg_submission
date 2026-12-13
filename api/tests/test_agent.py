"""The agent's speed test and job handling, against stand-ins for Ollama and the server.

The stand-ins answer in the shapes Ollama's API docs and docs/api.md describe. The timings
below are test inputs for checking arithmetic. Nothing here appears in the product.
"""
import importlib.util
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

spec = importlib.util.spec_from_file_location("agent", Path(__file__).resolve().parents[2] / "tools" / "agent.py")
agent_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(agent_mod)
MODEL = agent_mod.MODELS[0]


class StandIn:
    """One local server playing both Ollama and the Vitals server. Records every request."""
    def __init__(self):
        self.seen, self.loaded, self.downloaded = [], set(), {MODEL: 1_300_000_000, "not-on-the-list:1b": 5}
        self.token, self.next_job = None, None
        outer = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def answer(self, body, code=200):
                data = json.dumps(body).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self):
                outer.seen.append(("GET", self.path, None))
                if self.path == "/api/tags":
                    return self.answer({"models": [{"name": n, "size": s} for n, s in outer.downloaded.items()]})
                if self.path == "/agents/jobs/next":
                    job, outer.next_job = outer.next_job, None
                    return self.answer({"job": job})
                self.answer({"job": None})

            def do_POST(self):
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                outer.seen.append(("POST", self.path, body))
                if self.path == "/api/generate":
                    if body["model"] not in outer.downloaded:
                        return self.answer({"error": "model not found"}, 404)
                    if "prompt" not in body:                       # load or unload
                        (outer.loaded.discard if body.get("keep_alive") == 0 else outer.loaded.add)(body["model"])
                        return self.answer({"response": "", "done": True})
                    outer.loaded.add(body["model"])
                    n = body["options"]["num_predict"]             # 20 ms a token, 0.5 s to read the prompt
                    return self.answer({"response": "an answer", "done": True, "total_duration": 500_000_000 + n * 20_000_000,
                                        "prompt_eval_count": len(body["prompt"].split()), "prompt_eval_duration": 500_000_000,
                                        "eval_count": n, "eval_duration": n * 20_000_000})
                if self.path == "/agents/register":
                    outer.token = f"t{len(outer.posts(self.path))}"
                    return self.answer({"machine_id": 1, "agent_token": outer.token})
                if self.path in ("/agents/heartbeat", "/measurements") and self.headers.get("X-Agent-Token") != outer.token:
                    return self.answer({"code": "bad_agent"}, 401)
                self.answer({"ok": True})

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_port}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def posts(self, path):
        return [b for m, p, b in self.seen if m == "POST" and p == path]


@pytest.fixture
def rig():
    s = StandIn()
    a = agent_mod.Agent(s.url, {"name": "Test machine", "memory_gb": 16.0, "has_nvidia": False},
                        agent_mod.Ollama(s.url), say=lambda *_: None)
    assert a.beat()
    yield s, a
    s.http.shutdown()


def test_only_models_on_the_list_are_ever_offered(rig):
    s, a = rig
    assert list(a.ollama.downloaded()) == [MODEL]


def test_speed_test_reports_the_median_at_two_sizes(rig):
    s, a = rig
    assert a.self_test() == 2
    short, long = s.posts("/measurements")
    assert short["model_id"] == MODEL and short["source"] == "measured" and short["batch"] == 1
    assert (short["output_tokens"], long["output_tokens"]) == (32, 128)
    assert short["ms_per_token"] == 20.0 and short["first_token_s"] == 0.5
    assert long["input_tokens"] > short["input_tokens"]
    assert round(1 / short["requests_per_s"], 2) == 1.14          # 0.5 s + 32 x 20 ms
    prompts = [b["prompt"] for b in s.posts("/api/generate") if b.get("prompt", "").startswith("Request")]
    assert len(prompts) == 6 and len(set(prompts)) == 6           # three runs each, none identical, so none cached
    assert MODEL not in s.loaded and a.state["status"] == "idle"  # unloaded afterwards


def test_a_model_too_big_for_the_machine_is_skipped(rig):
    s, a = rig
    s.downloaded[MODEL] = 12_000_000_000          # 12 GB against 70% of 16 GB
    assert a.self_test() == 0 and s.posts("/measurements") == []


def reconnect(s, a):
    old = s.token
    s.token = None  # The server no longer knows this machine.
    assert not a.beat() and a.token is None
    assert a.beat() and a.token == s.token and a.token != old


def test_reconnect_retests_once_on_the_idle_poll_after_pending_jobs(rig):
    s, a = rig
    a.test_when_idle()  # startup
    assert len(s.posts("/measurements")) == 2
    reconnect(s, a)
    assert len(s.posts("/measurements")) == 2  # heartbeat does no model work
    s.next_job = {"id": 7, "kind": "serve", "model_id": MODEL}
    a.poll()
    a.poll()
    assert a.serving and MODEL in s.loaded and len(s.posts("/measurements")) == 2
    a.waiting.append({"id": 7, "kind": "stop"})
    a.poll()
    assert not a.serving and len(s.posts("/measurements")) == 2
    a.poll()
    assert len(s.posts("/measurements")) == 4
    assert a.beat()
    a.poll()
    assert len(s.posts("/measurements")) == 4


def test_reconnect_during_test_requires_a_new_pair_of_measurements(rig, monkeypatch):
    s, a = rig
    generate = a.ollama.generate

    def reset_during_warmup(*args):
        monkeypatch.setattr(a.ollama, "generate", generate)
        reconnect(s, a)
        return generate(*args)

    monkeypatch.setattr(a.ollama, "generate", reset_during_warmup)
    a.test_when_idle()
    assert s.posts("/measurements") == []
    a.poll()
    a.poll()
    assert [r["output_tokens"] for r in s.posts("/measurements")] == [32, 128]


@pytest.mark.parametrize("option", ["--once", "--skip-test"])
def test_skip_modes_never_run_speed_tests(rig, monkeypatch, option):
    s, a = rig
    poll = agent_mod.Agent.poll

    def rejoin_and_exit(agent):
        assert option == "--skip-test"
        reconnect(s, agent)
        poll(agent)
        raise KeyboardInterrupt

    monkeypatch.setattr("sys.argv", ["agent.py", "--server", s.url, "--ollama", s.url, "--name", "Test", option])
    monkeypatch.setattr(agent_mod, "detect", lambda: {**a.machine, "chip": "Test", "os": "Test"})
    monkeypatch.setattr(agent_mod.signal, "signal", lambda *_: None)
    monkeypatch.setattr(agent_mod.Agent, "poll", rejoin_and_exit)
    assert agent_mod.main() == 0
    assert s.posts("/measurements") == [] and s.posts("/api/generate") == []


def test_serve_try_and_stop(rig):
    s, a = rig
    a.handle({"id": 7, "kind": "serve", "model_id": MODEL})
    assert [b["status"] for b in s.posts("/agents/jobs/7/status")] == ["loading", "running"]
    assert MODEL in s.loaded and a.state == {"status": "running", "job_id": 7, "tokens_per_s": None}

    a.handle({"id": 8, "kind": "try", "model_id": MODEL, "prompt": "x" * 5000})
    sent = [b for b in s.posts("/api/generate") if b.get("prompt", "").startswith("x")][0]
    assert len(sent["prompt"]) == agent_mod.TRY_MAX_CHARS
    answer = s.posts("/agents/jobs/8/status")[0]
    assert answer == {"status": "stopped", "reply": "an answer", "tokens_per_s": 50.0}
    assert a.state["tokens_per_s"] == 50.0

    a.handle({"id": 7, "kind": "stop"})
    assert s.posts("/agents/jobs/7/status")[-1] == {"status": "stopped"}
    assert MODEL not in s.loaded and a.state["status"] == "idle"


def test_the_agent_refuses_anything_else(rig):
    s, a = rig
    a.handle({"id": 1, "kind": "serve", "model_id": "not-on-the-list:1b"})     # downloaded, but not on the list
    a.handle({"id": 2, "kind": "serve", "model_id": agent_mod.MODELS[1]})      # on the list, but not downloaded
    a.handle({"id": 3, "kind": "run", "command": "anything"})                  # not a kind of job at all
    a.handle({"id": 4, "kind": "try", "prompt": "hello"})                      # nothing is being served
    for i in (1, 2, 3, 4):
        assert s.posts(f"/agents/jobs/{i}/status")[0]["status"] == "failed"
    assert s.loaded == set() and not any("prompt" in b for b in s.posts("/api/generate"))


def test_leaving_unloads_and_says_goodbye(rig):
    s, a = rig
    a.handle({"id": 7, "kind": "serve", "model_id": MODEL})
    a.leave()
    assert MODEL not in s.loaded
    assert s.posts("/agents/heartbeat")[-1]["status"] == "leaving"


def test_the_training_task_learns_and_reports_its_speed():
    ticks = iter(range(10_000))
    got = agent_mod.train_task(400, clock=lambda: next(ticks))      # a counting clock: 400 steps, the same every run
    assert got["steps"] == 400 and got["loss_end"] < got["loss_start"]


def test_train_job_runs_reports_and_frees_the_machine(rig):
    s, a = rig
    a.handle({"id": 5, "kind": "train", "seconds": 0.3})
    first, last = s.posts("/agents/jobs/5/status")
    assert first == {"status": "running"} and last["status"] == "stopped"
    assert last["steps_per_s"] > 0 and "error" in last["note"]
    assert a.state["status"] == "idle" and a.state["job_id"] is None


def test_train_is_refused_while_serving_and_cannot_run_forever(rig):
    s, a = rig
    a.handle({"id": 7, "kind": "serve", "model_id": MODEL})
    a.handle({"id": 8, "kind": "train", "seconds": 5})
    assert s.posts("/agents/jobs/8/status")[0]["status"] == "failed" and a.state["status"] == "running"
    a.handle({"id": 9, "kind": "train", "seconds": "rm -rf"})        # anything but a number is refused
    assert s.posts("/agents/jobs/9/status")[0]["status"] == "failed"
    assert agent_mod.TRAIN_MAX_SECONDS <= 300


def test_answer_job_uses_a_listed_model_and_gives_the_memory_back(rig):
    s, a = rig
    a.handle({"id": 11, "kind": "answer", "model_id": MODEL, "prompt": "What is a GPU?"})
    first, last = s.posts("/agents/jobs/11/status")
    assert first == {"status": "running"}
    assert last == {"status": "stopped", "reply": "an answer", "tokens_per_s": 50.0}
    assert MODEL not in s.loaded and a.state["status"] == "idle"
    a.handle({"id": 12, "kind": "answer", "model_id": "not-on-the-list:1b", "prompt": "x"})
    assert s.posts("/agents/jobs/12/status")[0]["status"] == "failed"
