"""The built-in training task: started from the desk, takes the machine, frees it when it reports back."""
from .conftest import DESK


def join(client, name="Trainer", via="agent"):
    r = client.post("/agents/register", json={"name": name, "join_code": "test-join", "via": via, "chip": "Test chip",
                                              "os": "TestOS", "memory_gb": 16.0, "models_available": []}).json()
    return r["machine_id"], {"X-Agent-Token": r["agent_token"]}


def cell(client):
    return client.get("/capacity", headers=DESK).json()["rows"][0]["periods"][0]


def test_training_takes_the_machine_and_gives_it_back(client):
    mid, agent = join(client)
    assert client.post(f"/machines/{mid}/train", json={"seconds": 30}).status_code == 401          # desk only
    assert client.post(f"/machines/{mid}/train", json={"seconds": 9999}, headers=DESK).json()["code"] == "bad_seconds"
    job = client.post(f"/machines/{mid}/train", json={"seconds": 30}, headers=DESK).json()["job_id"]
    assert (cell(client)["task"], cell(client)["free"]) == (1, 0)
    assert client.post(f"/machines/{mid}/train", json={"seconds": 30}, headers=DESK).json()["code"] == "busy"

    # while it trains, a partner cannot take it
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": f"m{mid}", "max_gpus": 1}]}, headers=DESK).json()
    r = client.post("/deals", json={"end_customer": "Acme", "chip": f"m{mid}", "count": 1, "periods": 1},
                    headers={"X-Partner-Token": p["token"]})
    assert r.status_code == 409 and r.json()["code"] == "not_enough"

    # the machine picks it up once, with only a length; nothing else is sent
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": {"id": job, "kind": "train", "seconds": 30}}
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None}
    client.post(f"/agents/jobs/{job}/status", json={"status": "running"}, headers=agent)
    assert client.get("/machines", headers=DESK).json()["machines"][0]["jobs"][0]["kind"] == "train"

    client.post(f"/agents/jobs/{job}/status", json={"status": "stopped", "steps_per_s": 1234.5, "note": "loss 0.5 to 0.1"},
                headers=agent)
    m = client.get("/machines", headers=DESK).json()["machines"][0]
    assert m["jobs"] == [] and m["last_training"]["steps_per_s"] == 1234.5
    assert (cell(client)["task"], cell(client)["free"]) == (0, 1)                                   # free again straight away
    assert client.post("/deals", json={"end_customer": "Acme", "chip": f"m{mid}", "count": 1, "periods": 1},
                       headers={"X-Partner-Token": p["token"]}).status_code == 200


def test_stopping_a_task(client):
    mid, agent = join(client)
    assert client.post(f"/machines/{mid}/stop", headers=DESK).json()["code"] == "nothing_running"
    client.post(f"/machines/{mid}/train", json={"seconds": 60}, headers=DESK)
    client.post(f"/machines/{mid}/stop", headers=DESK)                 # never handed out: it just stops
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": None} and cell(client)["free"] == 1

    job = client.post(f"/machines/{mid}/train", json={"seconds": 60}, headers=DESK).json()["job_id"]
    client.get("/agents/jobs/next", headers=agent)
    client.post(f"/agents/jobs/{job}/status", json={"status": "running"}, headers=agent)
    client.post(f"/machines/{mid}/stop", headers=DESK)                 # already running: the machine is told to stop
    assert client.get("/agents/jobs/next", headers=agent).json() == {"job": {"id": job, "kind": "stop"}}
    assert cell(client)["task"] == 1                                    # still taken until it reports back
    client.post(f"/agents/jobs/{job}/status", json={"status": "stopped", "steps_per_s": 10}, headers=agent)
    assert cell(client)["free"] == 1


def test_a_browser_tab_can_train_but_still_cannot_be_sold(client):
    mid, agent = join(client, "A tab", via="browser")
    client.post("/agents/heartbeat", json={"status": "training"}, headers=agent)
    job = client.post(f"/machines/{mid}/train", json={"seconds": 10}, headers=DESK).json()["job_id"]
    assert client.get("/agents/jobs/next", headers=agent).json()["job"]["kind"] == "train" and job
    assert client.get("/allocable", headers=DESK).json()["chips"][0]["can_offer"] == 0


def test_a_browser_tab_with_a_model_can_be_offered_and_served(client):
    body = {"name": "A tab", "join_code": "test-join", "via": "browser", "chip": "Some GPU", "os": "Browser", "memory_gb": None}
    first = client.post("/agents/register", json={**body, "models_available": []}).json()
    chip = f"m{first['machine_id']}"
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": chip, "max_gpus": 1}]}, headers=DESK).json()
    h = {"X-Partner-Token": p["token"]}
    assert client.get("/allocable", headers=h).json()["chips"][0]["can_offer"] == 0      # no model yet

    again = client.post("/agents/register", json={**body, "models_available": ["qwen2.5:0.5b"]}).json()
    agent = {"X-Agent-Token": again["agent_token"]}
    assert again["machine_id"] == first["machine_id"]
    assert client.post("/measurements", json={"model_id": "qwen2.5:0.5b", "ms_per_token": 20.0, "batch": 1}, headers=agent).json() == {"ok": True}
    assert client.get("/allocable", headers=h).json()["chips"][0]["can_offer"] == 1
    assert client.get("/capacity", headers=DESK).json()["rows"][0]["serves"] is True

    deal = client.post("/deals", json={"end_customer": "Acme", "chip": chip, "count": 1, "periods": 1,
                                       "model_id": "qwen2.5:0.5b"}, headers=h).json()["deal_id"]
    client.post(f"/deals/{deal}/approve", headers=DESK)
    job = client.get("/agents/jobs/next", headers=agent).json()["job"]
    assert (job["kind"], job["model_id"]) == ("serve", "qwen2.5:0.5b")
