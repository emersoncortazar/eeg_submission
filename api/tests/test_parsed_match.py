"""The matcher accepts extracted workload facts without contacting a language model."""
import pytest

from api import settings
from api.common import iso, now
from .conftest import DESK
from .test_parse import request


def test_parsed_catalog_matches_manual_form(client):
    raw = request(users_at_peak=1, start="2028-02-29", periods=3,
                  questions=["How fast should it feel?"], assumptions=["One chat per person."])
    parsed = client.post("/match", json=dict(
        fleet="lightning_list", parsed=raw, start=iso(now()), periods=2))
    form = dict(kind="chat", model_id="llama3.2:1b", bits=16, users_at_peak=1,
                input_tokens=1000, output_tokens=250, context_tokens=4000,
                first_token_s=2, ms_per_token=100, start=raw["start"], periods=3)
    manual = client.post("/match", json=dict(fleet="lightning_list", form=form))
    assert parsed.status_code == manual.status_code == 200, parsed.text
    result, expected = parsed.json(), manual.json()
    for key in ("form", "memory", "options", "traffic"):
        assert result[key] == expected[key]
    assert result["questions"] == raw["questions"]
    assert raw["assumptions"][0] in result["assumptions"]
    assert set(expected["assumptions"]) <= set(result["assumptions"])
    both = client.post("/match", json=dict(fleet="lightning_list", form=form, parsed=raw))
    assert both.status_code == 400


def test_match_reports_peak_traffic(client, monkeypatch):
    def traffic(people):
        body = dict(fleet="lightning_list", parsed=request(users_at_peak=people), start=iso(now()), periods=2)
        result = client.post("/match", json=body)
        assert result.status_code == 200, result.text
        return result.json()["traffic"]

    assert traffic(200) == dict(people=200, seconds_between_requests=30, spare_percent=30, requests_per_hour=31200)
    monkeypatch.setattr(settings, "SECONDS_BETWEEN_REQUESTS", 60)
    monkeypatch.setattr(settings, "PEAK_HEADROOM", 1.125)
    assert traffic(1) == dict(people=1, seconds_between_requests=60, spare_percent=12.5, requests_per_hour=67.5)


def test_parsed_budget_still_limits_the_catalog(client):
    raw = request(users_at_peak=1, budget_per_month=0)
    result = client.post("/match", json=dict(fleet="lightning_list", text="Chat",
                         parsed=raw, start=iso(now()), periods=2))
    assert result.status_code == 409 and result.json()["code"] == "over_budget"


def test_parsed_booking_end_must_be_representable(client):
    raw = request(users_at_peak=1, start="9999-12-31", periods=520)
    result = client.post("/match", json=dict(fleet="lightning_list", parsed=raw))
    assert result.status_code == 400 and result.json()["code"] == "need_form"
    assert "start" not in result.json()["prefill"]


def test_missing_peak_keeps_schedule_and_budget_without_guessing_a_user_count(client):
    raw = request(start="2028-02-29", users_at_peak=None, periods=5, budget_per_month=500.25)
    result = client.post("/match", json=dict(fleet="lightning_list", parsed=raw))
    assert result.status_code == 400 and result.json()["code"] == "need_form"
    assert result.json()["prefill"] == dict(kind="chat", model_id="llama3.2:1b",
                                            start="2028-02-29", periods=5, budget_per_month=500.25)


@pytest.mark.parametrize("extra", [{"gpus": ["H100"]}, {"per_hour": 0}, {"input_tokens": -1}])
def test_reject_bad_extraction_and_keep_safe_fields(client, extra):
    raw = request(users_at_peak=1, **extra)
    result = client.post("/match", json=dict(fleet="lightning_list", text="Chat",
                         parsed=raw, start=iso(now()), periods=2))
    assert result.status_code == 400 and result.json()["code"] == "need_form"
    assert result.json()["prefill"] == dict(kind="chat", model_id="llama3.2:1b", users_at_peak=1)


def test_text_needs_extraction_and_private_fleet_checks_auth_first(client):
    body = dict(fleet="lightning_list", text="Chat", start=iso(now()), periods=2)
    raw = client.post("/match", json=body)
    assert raw.status_code == 400 and raw.json()["code"] == "need_form"
    private = client.post("/match", json=dict(body, fleet="ours", parsed={"gpus": ["H100"]}))
    assert private.status_code == 401


def test_parsed_live_match_obeys_measurements_precision_and_allocation(client):
    model = "llama3.2:1b"
    reg = client.post("/agents/register", json=dict(name="Test laptop", join_code="test-join",
                      memory_gb=16, models_available=[model])).json()
    chip = f"m{reg['machine_id']}"
    partner = client.post("/partners", headers=DESK, json={
        "name": "Test partner", "allocations": [{"chip": chip, "max_gpus": 1}]}).json()
    headers = {"X-Partner-Token": partner["token"]}

    def match(**fields):
        raw = request(users_at_peak=1, **fields)
        return client.post("/match", headers=headers, json=dict(
            fleet="ours", text="Chat", parsed=raw, start=iso(now()), periods=2))

    assert match().status_code == 409
    client.post("/measurements", headers={"X-Agent-Token": reg["agent_token"]}, json=dict(
        model_id=model, ms_per_token=20, first_token_s=0.2, input_tokens=1000, batch=1))
    result = match()
    assert result.status_code == 200, result.text
    assert result.json()["form"]["bits"] == 8
    assert result.json()["traffic"] == dict(people=1, seconds_between_requests=30,
                                            spare_percent=30, requests_per_hour=156)
    assert result.json()["options"][0]["gpus"][0]["chip_id"] == chip
    unsupported = match(bits=16)
    assert unsupported.status_code == 400 and unsupported.json()["code"] == "need_form"
    assert match(budget_per_month=100).status_code == 409
    client.put(f"/partners/{partner['id']}/allocations", headers=DESK, json={"allocations": []})
    assert match().status_code == 409
