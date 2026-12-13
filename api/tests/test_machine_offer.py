"""Only a free, priced machine that fits the task can win the quote."""
from contextlib import closing
from datetime import timedelta

import pytest

from api import db
from api.common import iso, now
from .conftest import DESK
from .test_dispatch import join, says, take

MODEL = "llama3.2:1b"
OTHER = "qwen2.5:0.5b"


def price(client, mid, rate):
    assert client.put(f"/machines/{mid}/price", headers=DESK, json={"price_per_hour": rate}).is_success


def preview(client, **need):
    reply = client.post("/rent/quote", headers=DESK, json={"kind": "answer", **need})
    assert reply.is_success, reply.text
    return reply.json()


def start(client, terms, switch=False):
    return client.post("/rent/start", headers=DESK, json={
        "kind": "answer", "prompt": "Hello", "quote": terms, "allow_switch": switch})


def test_lowest_rate_meeting_speed_and_model_and_explicit_zero(client):
    assert preview(client)["best"] is None
    for name, ms in [("Fast", 9), ("Enough", 40), ("Slow", 41)]:
        join(client, name, MODEL, ms)
    join(client, "Different", OTHER, 10, via="browser")
    assert preview(client)["counts"]["unpriced"] == 4
    for mid, rate in enumerate([0.6, 0.3, 0.1, 0], 1):
        price(client, mid, rate)
    offer = preview(client, model_id=MODEL, feel="normal")
    assert offer["best"]["name"] == "Enough" and offer["best"]["tokens_per_s"] == 25
    assert [x["name"] for x in offer["alternatives"]] == ["Fast"]
    assert preview(client, model_id=MODEL, feel="fast")["best"]["name"] == "Fast"
    assert preview(client, model_id=MODEL)["best"]["name"] == "Slow"
    free = preview(client)["best"]["quote"]
    assert free["price_per_hour"] == 0 and free["model_id"] == OTHER
    assert start(client, {**free, "price_per_hour": 0}).is_success   # browser sends integer zero


def test_latest_local_single_request_by_size_not_published_speed(client):
    agent = join(client, "Measured", MODEL)
    price(client, 1, 0.20)
    assert client.post("/measurements", headers=DESK, json={
        "chip_id": "m1", "model_id": MODEL, "source": "published",
        "source_note": "other hardware", "ms_per_token": 10}).is_success
    assert preview(client)["best"] is None
    for ms, note, batch in [(40, "short request", 1), (20, "short request", 1),
                            (50, "long request", 1), (5, "short request", 2)]:
        assert client.post("/measurements", headers=agent, json={
            "model_id": MODEL, "ms_per_token": ms, "source_note": note, "batch": batch}).is_success
    assert preview(client, sample="short", feel="fast")["best"]["tokens_per_s"] == 50
    assert preview(client, sample="long", feel="fast")["best"] is None
    assert preview(client, sample="long")["best"]["tokens_per_s"] == 20
    assert client.post("/measurements", headers=agent, json={
        "model_id": MODEL, "ms_per_token": None, "source_note": "did not fit"}).is_success
    assert preview(client)["best"] is None


def test_load_memory_and_upcoming_commitments_are_checked_at_start(client):
    agent = join(client, "Machine", MODEL, 20)
    price(client, 1, 0.2)
    terms = preview(client)["best"]["quote"]
    for live in ({"processor_pct": 100}, {"memory_pct": 99}):
        says(client, agent, **live)
        assert preview(client)["best"] is None and start(client, terms).status_code == 409
    says(client, agent)
    with closing(db.connect()) as con:
        con.execute("INSERT INTO placements (kind, machine_id, gpus, start, end) VALUES ('commitment', 1, 1, ?, ?)",
                    (iso(now() + timedelta(seconds=30)), iso(now() + timedelta(minutes=3))))
    assert preview(client)["counts"]["busy"] == 1
    assert start(client, terms, True).status_code == 409 and take(client, agent) is None


def test_switch_requires_consent_same_model_and_no_price_increase(client):
    chosen = join(client, "First", MODEL, 12)
    spare = join(client, "Spare", MODEL, 15)
    other = join(client, "Different model", OTHER, 10)
    price(client, 1, 0.20)
    price(client, 2, 0.25)
    terms = preview(client, feel="fast")["best"]["quote"]
    price(client, 3, 0.10)
    price(client, 1, 0.30)
    assert start(client, terms, True).json()["code"] == "quote_changed"
    assert start(client, {**terms, "price_per_hour": 10}, True).status_code == 409
    assert client.post("/agents/heartbeat", headers=chosen, json={"status": "leaving"}).is_success
    price(client, 2, 0.20)
    assert start(client, terms).status_code == 409
    assert start(client, terms, "false").status_code == 409
    # Another speed test arrives while the renter is reviewing the offer.
    assert client.post("/measurements", headers=spare, json={"model_id": MODEL, "ms_per_token": 45}).is_success
    assert start(client, terms, True).status_code == 409
    assert client.post("/measurements", headers=spare, json={"model_id": MODEL, "ms_per_token": 15}).is_success
    rental = start(client, terms, True).json()
    assert rental["machine"]["name"] == "Spare" and rental["quote"]["price_per_hour"] == 0.20
    assert take(client, spare)["model_id"] == MODEL and take(client, other) is None


def test_reusing_a_name_does_not_revalidate_an_old_offer(client):
    join(client, "Machine", MODEL, 25)
    price(client, 1, 0.20)
    terms = preview(client)["best"]["quote"]
    replacement = join(client, "Machine", MODEL, 25)
    assert start(client, terms, True).status_code == 409 and take(client, replacement) is None


def test_simple_training_needs_no_text_model(client):
    tab = join(client, "Tab", via="browser")
    price(client, 1, 0.10)
    assert preview(client)["best"] is None
    job = {"kind": "train", "seconds": 5}
    offer = preview(client, **job)["best"]
    assert offer["model_id"] is None and offer["tokens_per_s"] is None
    assert client.post("/rent/start", headers=DESK, json={**job, "quote": offer["quote"]}).is_success
    assert take(client, tab)["seconds"] == 5


@pytest.mark.parametrize("need", [
    {"kind": "script"}, {"kind": "answer", "model_id": []}, {"kind": "answer", "feel": {}},
    {"kind": "answer", "sample": "unknown"}, {"kind": "train", "seconds": True},
    {"kind": "train", "seconds": 61}, {"kind": "train", "seconds": 5, "model_id": OTHER},
])
def test_invalid_task_is_rejected_before_looking_for_a_machine(client, need):
    assert client.post("/rent/quote", headers=DESK, json=need).status_code == 400


def test_browser_keeps_its_tests_but_new_registration_needs_its_own(client):
    agent = join(client, "Tab", via="browser")
    price(client, 1, 0.2)
    client.post("/measurements", headers=agent, json={
        "model_id": OTHER, "ms_per_token": 17, "batch": 1, "source_note": "browser self-test, short request"})
    ready = {"name": "Tab", "join_code": "test-join", "via": "browser", "models_available": [OTHER]}
    assert client.post("/agents/register", headers=agent, json=ready).is_success
    assert preview(client, feel="fast")["best"]["name"] == "Tab"
    assert preview(client, sample="long", feel="fast")["best"] is None
    assert preview(client, sample="long")["best"]["test"] == "short"
    assert client.post("/agents/register", json=ready).is_success
    assert preview(client)["best"] is None
