"""Estimates from the catalog, with no calls to hardware or a provider."""
import pytest

from api import settings
from api.matcher.lightning import CATALOG
from api.matcher.live import MODELS
from api.matcher.speed import speed
from .test_lightning import ask


def test_batch_shares_decode_but_does_not_multiply_prompt_time():
    chip = next(c for c in CATALOG["chips"] if c["id"] == "H200")
    model = MODELS["llama-3.3-70b"]
    single = speed(chip, model, 1000, 250, 1, bits=8, context_tokens=4000)
    many = speed(chip, model, 1000, 250, 32, bits=8, context_tokens=4000)
    tokens_per_s = chip["compute_tflops"] * 1e12 * settings.EFF_COMPUTE / (2 * model["params_billion"] * 1e9)
    assert single["first_token_s"] == pytest.approx(1000 / tokens_per_s)
    assert many["first_token_s"] == single["first_token_s"]
    # One request is limited by memory reads. At 32 the GPU runs out of compute first.
    assert single["requests_per_s"] == pytest.approx(1000 / (250 * single["ms_per_token"]))
    assert many["requests_per_s"] == pytest.approx(tokens_per_s / 1250)


def h200_count(client, people):
    response = ask(client, "llama-3.3-70b", people, bits=8)
    assert response.status_code == 200, response.text
    best = response.json()["options"][0]
    assert [gpu["chip_id"] for gpu in best["gpus"]] == ["H200"]
    return best["gpus"][0]["count"]


def test_normal_70b_chat_at_200_people(client):
    # NVIDIA measured 2 H200 serving 100 requests at once for this model (docs/recommender-plan.md).
    # It was 22 with a fixed batch, and 5 with a request every 30 seconds.
    assert h200_count(client, 200) == 2


def test_doubling_peak_users_scales_capacity(client):
    # Integer GPU counts can round up by one.
    at_200 = h200_count(client, 200)
    assert h200_count(client, 400) in (2 * at_200 - 1, 2 * at_200)
