"""Regression test for the partner demo. Only the machines are simulated."""
import time
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from api import settings
from api.common import iso, now
from api.main import app
from .conftest import DESK


@pytest.mark.parametrize("model", ["llama3.2:1b", "qwen2.5:0.5b"])
def test_match_to_release(client, monkeypatch, model):
    monkeypatch.setattr(settings, "TRY_TIMEOUT_S", 5)

    def post(path, headers, **body):
        r = client.post(path, headers=headers, json=body)
        assert r.status_code == 200, (path, r.text)
        return r.json()

    def machine(name, ms):
        reg = post("/agents/register", {}, name=name, join_code="test-join",
                   memory_gb=16, models_available=[model])
        agent = {"X-Agent-Token": reg["agent_token"]}
        post("/measurements", agent, model_id=model, batch=1,
             ms_per_token=ms, input_tokens=1000, first_token_s=0.2)
        return f"m{reg['machine_id']}", agent

    first, agent = machine("Test machine A", 30)
    second, other = machine("Test machine B", 15)

    def partner(name):
        allocations = [dict(chip=k, max_gpus=1) for k in (first, second)]
        p = post("/partners", DESK, name=name, allocations=allocations)
        return {"X-Partner-Token": p["token"]}

    a, b = partner("Test partner A"), partner("Test partner B")
    form = dict(kind="chat", model_id=model, bits=16, users_at_peak=1, input_tokens=1000,
                output_tokens=250, context_tokens=4000, first_token_s=2, ms_per_token=100,
                start=iso(now()), periods=2)

    def match(headers):
        return post("/match", headers, fleet="ours", form=form)["options"][0]

    def poll(headers):
        return client.get("/agents/jobs/next", headers=headers).json()["job"]

    card = match(a)
    gpu = card["gpus"][0]
    assert card["available"] and card["model_id"] == model and gpu["chip_id"] == first
    deal = post("/deals", a, end_customer="Test customer", chip=gpu["chip_id"],
                count=gpu["count"], shape=gpu.get("shape", 1), model_id=card["model_id"],
                start=None, periods=form["periods"], seller_name=None)
    path = f"/deals/{deal['deal_id']}"
    assert deal["status"] == "requested" and deal["hold"]["expires_at"]
    assert poll(agent) is None
    assert match(b)["gpus"][0]["chip_id"] == second
    assert client.get("/deals", headers=b).json()["deals"] == []

    assert post(path + "/approve", DESK)["status"] == "approved"
    serve = poll(agent)
    assert serve["kind"] == "serve" and serve["model_id"] == model
    assert poll(other) is None and poll(agent) is None
    status = f"/agents/jobs/{serve['id']}/status"
    post(status, agent, status="running")
    assert client.get("/deals", headers=a).json()["deals"][0]["job"]["status"] == "running"

    # The server waits for a reply while the test agent picks up its question.
    with ThreadPoolExecutor(max_workers=1) as pool, TestClient(app) as caller:
        answer = pool.submit(caller.post, path + "/try", headers=a, json={"prompt": "Test question"})
        deadline = time.monotonic() + 4
        while time.monotonic() < deadline:
            job = poll(agent)
            if job:
                break
            time.sleep(0.02)
        assert job and job["kind"] == "try" and job["model_id"] == model
        assert job["prompt"] == "Test question"
        post(f"/agents/jobs/{job['id']}/status", agent, status="stopped", reply="Test reply")
        result = answer.result().json()
        assert result["model_id"] == model and result["reply"] == "Test reply"

    assert post(path + "/release", DESK)["status"] == "released"
    assert poll(agent) == {"kind": "stop", "id": serve["id"]}
    post(status, agent, status="stopped")
    assert match(b)["gpus"][0]["chip_id"] == first
    print(model, "matched, held, approved, answered, released and matched again")
