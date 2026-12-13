from api.common import iso, now
from .conftest import DESK


def test_match_form(client):
    model = "llama3.2:1b"
    form = dict(kind="chat", model_id=model, bits=16, users_at_peak=1,
                input_tokens=1000, output_tokens=250, context_tokens=4000,
                ms_per_token=100, first_token_s=2, start=iso(now()), periods=2)
    body = dict(fleet="ours", form=form, start=form["start"], periods=2)
    reg = client.post("/agents/register", json=dict(name="Test machine", join_code="test-join",
                      memory_gb=16, models_available=[model])).json()
    chip = f"m{reg['machine_id']}"
    agent = {"X-Agent-Token": reg["agent_token"]}
    partner = client.post("/partners", headers=DESK, json={
        "name": "Test partner", "allocations": [{"chip": chip, "max_gpus": 1}]}).json()
    headers = {"X-Partner-Token": partner["token"]}

    def match():
        return client.post("/match", headers=headers, json=body)

    assert client.post("/match", json=body).status_code == 401
    assert match().status_code == 409
    client.post("/measurements", headers=agent, json=dict(
        model_id=model, ms_per_token=20, first_token_s=0.2, input_tokens=1000, batch=1))
    result = match()
    assert result.status_code == 200, result.text
    card = result.json()["options"][0]
    print("POST /match", result.status_code, card["label"], card["gpus"][0]["chip"], card["model_id"])
    assert card["per_hour"] is None and card["ms_per_token"]["value"] == 20
    assert card["gpus"][0]["chip_id"] == chip and card["model_id"] == model
    assert result.json()["memory"]["total_gb"] > 0
    form["ms_per_token"] = 10
    assert match().status_code == 409
    form["ms_per_token"] = 100
    form["users_at_peak"] = 0
    assert match().status_code == 400
    form["users_at_peak"] = 1
    form["budget_per_month"] = 100
    assert match().status_code == 409
    form["budget_per_month"] = None
    client.put(f"/partners/{partner['id']}/allocations", headers=DESK, json={"allocations": []})
    assert match().status_code == 409
