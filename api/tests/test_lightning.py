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

    assert client.post("/match", json=body).status_code == 401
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
    form.update(ms_per_token=100, users_at_peak=5000)
    large = match().json()["options"][0]
    assert sum(g["count"] for g in large["gpus"]) > 1
    form["model_id"] = "missing"
    assert match().status_code == 400
    with db.transaction() as con:
        for table in ("deals", "holds", "placements", "jobs"):
            assert not con.execute(f"SELECT 1 FROM {table}").fetchone()
