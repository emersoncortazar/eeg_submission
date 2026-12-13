"""Sending a job to the data center: the right free machine is chosen, a full fleet makes a queue, the queue drains."""
from api import db

from .conftest import DESK


def join(client, name, model=None, ms=None, via="agent"):
    r = client.post("/agents/register", json={"name": name, "join_code": "test-join", "via": via, "chip": "Test chip",
                                              "os": "TestOS", "memory_gb": 16.0, "models_available": [model] if model else []}).json()
    agent = {"X-Agent-Token": r["agent_token"]}
    if ms:
        client.post("/measurements", json={"model_id": model, "ms_per_token": ms, "batch": 1}, headers=agent)
    return agent


def jobs(client):
    return {j["id"]: j for j in client.get("/jobs", headers=DESK).json()["jobs"]}


def take(client, agent):
    return client.get("/agents/jobs/next", headers=agent).json()["job"]


def finish(client, agent, job, **more):
    client.post(f"/agents/jobs/{job['id']}/status", json={"status": "stopped", **more}, headers=agent)


def test_only_the_desk_can_send_and_the_job_must_make_sense(client):
    assert client.post("/jobs", json={"kind": "answer", "prompt": "hi"}).status_code == 401
    for body, code in [({"kind": "shell", "prompt": "rm -rf"}, "bad_kind"), ({"kind": "answer", "prompt": " "}, "no_prompt"),
                       ({"kind": "train", "seconds": 99999}, "bad_seconds"), ({"kind": "answer", "prompt": "hi", "copies": 500}, "bad_copies")]:
        assert client.post("/jobs", json=body, headers=DESK).json()["code"] == code


def test_a_question_goes_to_the_slowest_machine_that_is_fast_enough(client):
    slow = join(client, "Slow", "m", 30.0)
    fast = join(client, "Fast", "m", 10.0)
    untested = join(client, "Untested", "m")
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q", "feel": "normal"}, headers=DESK).json()["job_ids"][0]   # limit 40 ms
    b = client.post("/jobs", json={"kind": "answer", "prompt": "q", "feel": "fast"}, headers=DESK).json()["job_ids"][0]     # limit 20 ms
    got = jobs(client)
    assert got[a]["machine"] == "Slow" and "slowest free machine that is fast enough" in got[a]["reason"]
    assert got[b]["machine"] == "Fast"
    assert take(client, untested) is None                         # a machine with no speed test is never chosen
    job = take(client, slow)
    assert job == {"id": a, "kind": "answer", "model_id": "m", "prompt": "q"}      # a model it has and the question; nothing else
    finish(client, slow, job, reply="an answer", tokens_per_s=33.3)
    done = jobs(client)[a]
    assert (done["status"], done["reply"], done["tokens_per_s"]) == ("stopped", "an answer", 33.3)
    assert take(client, fast)["id"] == b


def test_when_nothing_meets_the_limit_the_fastest_free_machine_is_used_and_it_says_so(client):
    join(client, "Slow", "m", 90.0)
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q", "feel": "fast"}, headers=DESK).json()["job_ids"][0]
    j = jobs(client)[a]
    assert j["machine"] == "Slow" and "No free machine meets the limit" in j["reason"]


def test_a_full_fleet_makes_a_queue_and_the_queue_drains(client):
    one = join(client, "One", "m", 30.0)
    two = join(client, "Two", "m", 10.0)
    ids = client.post("/jobs", json={"kind": "answer", "prompt": "q", "copies": 3}, headers=DESK).json()["job_ids"]
    got = jobs(client)
    assert [got[i]["status"] for i in ids] == ["queued", "queued", "waiting"]
    assert {got[ids[0]]["machine"], got[ids[1]]["machine"]} == {"One", "Two"} and got[ids[2]]["machine"] is None
    assert got[ids[2]]["note"].startswith("Waiting for a free machine")
    rows = {r["site"]: r["periods"][0] for r in client.get("/capacity", headers=DESK).json()["rows"]}
    assert rows["One"]["task"] == 1 and rows["One"]["free"] == 0          # the Board shows both busy

    first = take(client, one)
    finish(client, one, first, reply="x", tokens_per_s=30)
    assert jobs(client)[ids[2]]["machine"] == "One"                       # the one that finished takes the next in line
    assert take(client, one)["id"] == ids[2]
    assert take(client, two)["id"] in ids[:2]


def test_training_goes_to_a_machine_that_cannot_serve_first(client):
    join(client, "Server", "m", 10.0)
    tab = join(client, "Plain tab", via="browser")
    a, b = client.post("/jobs", json={"kind": "train", "seconds": 10, "copies": 2}, headers=DESK).json()["job_ids"]
    got = jobs(client)
    assert got[a]["machine"] == "Plain tab" and "cannot serve a model" in got[a]["reason"]
    assert got[b]["machine"] == "Server"
    assert take(client, tab) == {"id": a, "kind": "train", "seconds": 10}


def test_a_machine_holding_a_deal_is_not_given_a_sent_job(client):
    agent = join(client, "Held", "m", 10.0)
    mid = client.get("/machines", headers=DESK).json()["machines"][0]["chip_id"]
    p = client.post("/partners", json={"name": "A", "allocations": [{"chip": mid, "max_gpus": 1}]}, headers=DESK).json()
    client.post("/deals", json={"end_customer": "Acme", "chip": mid, "count": 1, "periods": 1}, headers={"X-Partner-Token": p["token"]})
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    assert jobs(client)[a]["status"] == "waiting" and take(client, agent) is None


def test_a_job_one_machine_cannot_run_is_tried_on_another(client):
    old = join(client, "Old agent", "m", 30.0)        # chosen first: it is the slowest
    new = join(client, "New agent", "m", 10.0)
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    job = take(client, old)
    client.post(f"/agents/jobs/{job['id']}/status", json={"status": "failed", "note": "That is not a kind of job this agent runs."}, headers=old)
    j = jobs(client)[a]
    assert j["status"] == "queued" and j["machine"] == "New agent"
    assert take(client, old) is None                                     # never sent back to the machine that refused it
    finish(client, new, take(client, new), reply="ok", tokens_per_s=50)
    assert jobs(client)[a]["status"] == "stopped"


def test_a_job_that_fails_everywhere_is_given_up(client):
    only = join(client, "Only", "m", 10.0)
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    client.post(f"/agents/jobs/{take(client, only)['id']}/status", json={"status": "failed", "note": "no"}, headers=only)
    j = jobs(client)[a]
    assert j["status"] == "waiting" and "could not run it" in j["note"]   # waits for a different machine; none will take it twice
    assert take(client, only) is None
    con = db.connect()                    # time passes: a waiting job must not be given up on as "late"
    con.execute("UPDATE placements SET end = '2000-01-01T00:00:00Z'")
    con.close()
    assert jobs(client)[a]["status"] == "waiting"


def test_a_spreadsheet_machine_is_never_sent_a_job(client):
    from .test_import import book, send
    send(client, book(Inventory=[["Test site", "H100", 1, 8]]))
    j = client.post("/jobs", json={"kind": "train", "seconds": 10}, headers=DESK).json()["job_ids"][0]
    assert jobs(client)[j]["machine"] is None          # waits: the only machine has no agent
    agent = join(client, "Machine")
    client.post("/agents/heartbeat", json={"status": "idle"}, headers=agent)
    assert take(client, agent)["kind"] == "train"


def says(client, agent, **live):
    client.post("/agents/heartbeat", json={"status": "idle", "live": live}, headers=agent)


def advice(client, feel="any"):
    return {m["name"]: m for m in client.get(f"/recommend?feel={feel}", headers=DESK).json()["machines"]}


def test_a_machine_that_uses_its_graphics_chip_comes_first(client):
    says(client, join(client, "On processor", "llama3.2:1b", 30.0), runs_on="processor")
    says(client, join(client, "On GPU", "qwen2.5:0.5b", 10.0, via="browser"), runs_on="gpu")
    got = advice(client)
    assert got["On GPU"]["verdict"] == "best" and "graphics chip" in got["On GPU"]["reason"]
    assert got["On processor"]["verdict"] == "could"
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    assert jobs(client)[a]["machine"] == "On GPU"             # what is recommended is what happens
    assert advice(client)["On GPU"]["verdict"] == "busy"


def test_too_little_free_memory_or_a_full_processor_rules_a_machine_out(client):
    says(client, join(client, "Full memory", "llama3.2:1b", 30.0), memory_pct=95)       # 0.8 GB of 16 free; the model needs 1.5
    says(client, join(client, "Busy", "llama3.2:1b", 30.0), processor_pct=97, memory_pct=20)
    got = advice(client)
    assert got["Full memory"]["verdict"] == "no" and "0.8 GB is free" in got["Full memory"]["reason"]
    assert got["Busy"]["verdict"] == "no" and "97%" in got["Busy"]["reason"]
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    assert jobs(client)[a]["status"] == "waiting"
    join(client, "Roomy", "llama3.2:1b", 12.0)
    assert jobs(client)[a]["machine"] == "Roomy"


def test_recommend_is_for_the_desk_and_explains_the_rest(client):
    assert client.get("/recommend").status_code == 401
    join(client, "Slow", "m", 90.0)
    join(client, "No model")
    got = advice(client, "fast")
    assert got["Slow"]["verdict"] == "best" and "No free machine meets the limit" in got["Slow"]["reason"]
    assert got["No model"]["verdict"] == "no" and "no model" in got["No model"]["reason"]


def test_a_job_moves_to_another_machine_when_its_machine_leaves(client):
    gone = join(client, "Gone", "big", 30.0)
    stays = join(client, "Stays", "small", 10.0)         # a different model: the sender named none, so either will do
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
    old = take(client, gone)
    client.post(f"/agents/jobs/{a}/status", json={"status": "running"}, headers=gone)
    client.post("/agents/heartbeat", json={"status": "leaving"}, headers=gone)
    new = take(client, stays)
    assert (new["id"], new["model_id"]) == (a, "small")
    assert "the machine before it left" in jobs(client)[a]["reason"]
    late = client.post(f"/agents/jobs/{old['id']}/status", json={"status": "stopped", "reply": "late"}, headers=gone)
    assert late.status_code == 404                        # the old machine can no longer answer for it
    finish(client, stays, new, reply="done", tokens_per_s=50)
    assert jobs(client)[a]["reply"] == "done"


def test_a_job_waits_for_its_machine_to_come_back_but_not_forever(client):
    for n in range(3):
        only = join(client, "Only", "m", 10.0)            # joining again under the same name is a restart
        if n == 0:
            a = client.post("/jobs", json={"kind": "answer", "prompt": "q"}, headers=DESK).json()["job_ids"][0]
        assert take(client, only)["id"] == a
        client.post("/agents/heartbeat", json={"status": "leaving"}, headers=only)
        jobs(client)
    assert jobs(client)[a]["status"] == "failed"


def test_a_job_that_named_its_model_keeps_it_when_it_moves(client):
    gone = join(client, "Gone", "big", 30.0)
    join(client, "Other", "small", 10.0)
    a = client.post("/jobs", json={"kind": "answer", "prompt": "q", "model_id": "big"}, headers=DESK).json()["job_ids"][0]
    take(client, gone)
    client.post("/agents/heartbeat", json={"status": "leaving"}, headers=gone)
    assert jobs(client)[a]["status"] == "waiting"


def test_a_task_started_on_one_machine_does_not_move(client):
    gone = join(client, "Gone")
    join(client, "Other")
    mid = client.get("/machines", headers=DESK).json()["machines"][0]["id"]
    a = client.post(f"/machines/{mid}/train", json={"seconds": 30}, headers=DESK).json()["job_id"]
    take(client, gone)
    client.post("/agents/heartbeat", json={"status": "leaving"}, headers=gone)
    assert jobs(client)[a]["status"] == "failed"
