from api import db, settings
from api.common import iso, now
from .conftest import DESK


def test_lightning_list(client, monkeypatch):
    monkeypatch.setattr(settings, "PERIOD_MINUTES", 10)
    p = client.post("/partners", headers=DESK, json={"name": "Test partner"}).json()
    headers = {"X-Partner-Token": p["token"]}
    form = dict(kind="chat", model_id="llama3.2:1b", bits=16, users_at_peak=1,
                input_tokens=1000, output_tokens=250, context_tokens=4000,
                first_token_s=2, ms_per_token=100, budget_per_month=396)
    body = dict(fleet="lightning_list", form=form, start=iso(now()), periods=2)

    def match():
        return client.post("/match", headers=headers, json=body)

    assert client.post("/match", json=body).status_code == 200        # sizing is open to anyone
    assert client.post("/match", json={**body, "fleet": "ours"}).status_code == 401      # our machines are not
    response = match()
    assert response.status_code == 200, response.text
    cards = response.json()["options"]
    best = cards[0]
    assert best["label"] == "Recommended" and best["gpus"][0]["chip_id"] == "T4"
    assert best["per_hour"] == 0.55 and best["per_month"] == 396
    assert best["for_term"] == 0.18 and best["gpus"][0]["count"] == 1
    assert all(c["available"] is None and "Availability not connected" in c["rests_on"] for c in cards)
    print("POST /match lightning_list 200", best["label"], "T4", best["per_month"], "USD/month")
    form["budget_per_month"] = 395
    assert match().json()["code"] == "over_budget"
    form["budget_per_month"] = None
    form["ms_per_token"] = 0.0001
    assert match().json()["code"] == "no_match"
    form.update(ms_per_token=100, users_at_peak=50000)   # enough people that one GPU is not enough
    large = match().json()["options"][0]
    assert sum(g["count"] for g in large["gpus"]) > 1
    form["model_id"] = "missing"
    assert match().status_code == 400
    with db.transaction() as con:
        for table in ("deals", "holds", "placements", "jobs"):
            assert not con.execute(f"SELECT 1 FROM {table}").fetchone()


def ask(client, model, users, bits=16, kind="chat"):
    form = dict(kind=kind, model_id=model, bits=bits, users_at_peak=users, input_tokens=1000, output_tokens=250, context_tokens=4000,
                first_token_s=2.0, ms_per_token=100.0, budget_per_month=None)
    return client.post("/match", json=dict(fleet="lightning_list", form=form, start=iso(now()), periods=4))


def test_it_says_why_the_cheaper_ones_were_not_picked(client):
    # Mistral 7B has no load test of its own, so this answer still comes from the formula.
    best = ask(client, "mistral-7b", 200).json()["options"][0]
    assert [g["chip"] for g in best["gpus"]] == ["A100"]
    assert "T4 costs less but does not have enough memory" in best["reason"] and "x L4, which costs more" in best["reason"]
    assert "L40S" not in best["reason"]                 # it costs more, so it needs no explaining


def test_a_big_model_fits_only_with_fewer_bits(client):
    assert ask(client, "llama-3.3-70b", 20).json()["code"] == "no_match"
    assert ask(client, "llama-3.3-70b", 20, bits=8).json()["options"][0]["gpus"][0]["chip"] == "H200"


def test_a_gpu_sold_only_in_eights_is_never_sized_one_at_a_time(client):
    for model, people in (("qwen2.5-32b", 100), ("llama-3.3-70b", 20)):
        options = ask(client, model, people, bits=8).json()["options"]
        assert options and all(g["chip"] != "B200" for o in options for g in o["gpus"])


def test_every_model_offered_has_its_facts_and_a_source(client):
    models = client.get("/models").json()["models"]
    assert [m["params_billion"] for m in models] == sorted(m["params_billion"] for m in models)
    assert len({m["id"] for m in models}) >= 8
    assert all(m["source_url"].startswith("https://") for m in models)
    assert client.get("/status").json()["recommend_ready"] is True


def test_qwen_14b_list_estimate(client):
    response = ask(client, "qwen2.5-14b", 1, bits=8)
    assert response.status_code == 200, response.text
    result = response.json()
    # 14.7B parameters at one byte each plus serving overhead, and a 4,000-token cache.
    assert result["memory"]["model_gb"] == round(14.7 * settings.SERVING_OVERHEAD, 3)
    assert result["memory"]["users_gb"] == round(2 * 4000 * 48 * 8 * 128 * 2 / 1e9, 3)
    assert result["options"][0]["model_id"] == "qwen2.5-14b"
    assert all(option["available"] is None for option in result["options"])

    form = dict(result["form"], context_tokens=32769)
    too_long = client.post("/match", json=dict(fleet="lightning_list", form=form))
    assert too_long.status_code == 400 and too_long.json()["code"] == "bad_task"
