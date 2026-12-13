"""Check GPU group pricing and the boundary between measurements and estimates."""
from dataclasses import asdict, replace

import pytest

from api.common import iso, now
from api.matcher.benchmarks import catalog_units
from api.matcher.lightning import CATALOG
from api.matcher.live import MODELS
from api.matcher.throughput import capacity_for
from api.matcher.traffic import TrafficSlice
from api.matcher.workload import Workload

CHIPS = {c["id"]: c for c in CATALOG["chips"]}


@pytest.fixture
def chat():
    return Workload(kind="chat", model_id="llama-3.3-70b", bits=8, users_at_peak=200,
                    input_tokens=1000, output_tokens=250, context_tokens=4000,
                    first_token_s=2, ms_per_token=100, start=iso(now()), periods=4)


def match(client, work, **updates):
    form = asdict(replace(work, **updates))
    return client.post("/match", json={"fleet": "lightning_list", "form": form})


def capacity(w, prompt, reply, gpu="H200"):
    units = list(catalog_units(w, [CHIPS[gpu]], {(prompt, reply)}))
    assert len(units) == 1
    return capacity_for(units[0], MODELS[w.model_id], TrafficSlice(prompt, reply, 1), w)


def test_rate_uses_the_tested_reply_length_and_whole_group(chat):
    rate, row = capacity(chat, 1000, 250)
    assert (row["gpu_count"], row["input_tokens"], row["output_tokens"]) == (2, 1000, 1000)
    assert rate == pytest.approx(3273.32 / 1000)
    # 150 full contexts do not fit. With a shorter window the faster test qualifies.
    assert row["concurrency"] == 100
    assert capacity(replace(chat, context_tokens=2000), 1000, 1000)[1]["concurrency"] == 250
    assert capacity(chat, 2000, 250)[0] == pytest.approx(857.45 / 500)


@pytest.mark.parametrize("limit", [{"first_token_s": 0.30}, {"ms_per_token": 25}])
def test_time_limits_can_drop_a_row(chat, limit):
    assert capacity(replace(chat, **limit), 1000, 250)[1]["concurrency"] == 50


def test_failure_is_different_from_missing_data(chat):
    # A failed published test cannot be rescued by the faster spec-sheet estimate.
    assert capacity(replace(chat, first_token_s=0.05), 1000, 250) == (0, None)
    # No 4-bit test and no close test for a 2k/1k request. Keep the single-GPU fallback.
    for w, prompt, reply in [(replace(chat, bits=4), 1000, 250), (chat, 2000, 1000)]:
        rate, source = capacity(w, prompt, reply)
        assert rate > 0 and source is None


def test_group_cost_and_evidence(client, chat):
    result = match(client, chat).json()
    assert result["traffic"]["requests_per_hour"] == 7200
    assert result["traffic"]["spare_percent"] == 15
    best = result["options"][0]
    assert best["gpus"] == [dict(chip_id="H200", chip="H200", count=2, shape=2)]
    assert (best["per_hour"], best["per_month"]) == (9, 6480)
    assert best["available"] is None and best["ms_per_token"] is None
    assert best["evidence"]["kind"] == "calculated"
    assert "larger" in best["evidence"]["note"] and "FP8" in best["evidence"]["note"]
    assert best["evidence"]["source_url"].startswith("https://docs.nvidia.com/")
    assert any("3273.32" in line for line in best["working"])
    assert any("857.45" in line for line in best["working"])
    assert match(client, chat, budget_per_month=6479).json()["code"] == "over_budget"


def test_whole_groups_and_reserve_once(client, chat):
    # Each person sends one request per 100 s. Use 85% of capacity once.
    # At 75% short and 25% long requests, one pair covers 226.72 people.
    for people, n in [(226, 2), (227, 4), (400, 4)]:
        best = match(client, chat, users_at_peak=people).json()["options"][0]
        assert best["gpus"][0]["count"] == n
        assert best["per_hour"] == n * 4.5


def test_bf16_short_prompt_and_no_coverage_for_long_prompt(client, chat):
    best = match(client, chat, bits=16, input_tokens=500, users_at_peak=20).json()["options"][0]
    assert best["gpus"][0]["shape"] == 2
    assert "BF16" in best["evidence"]["note"]
    assert match(client, chat, bits=16).json()["code"] == "no_match"


def test_formula_only_has_no_nim_attribution(client, chat):
    for model in ["mistral-7b"]:        # the only small model with no load test behind it
        best = match(client, chat, model_id=model, users_at_peak=20, bits=16).json()["options"][0]
        assert best["evidence"]["kind"] == "calculated"
        assert "source_url" not in best["evidence"]
        assert "NVIDIA" not in best["evidence"]["note"]


def test_our_own_l4_test_is_used_and_named(client, chat):
    """We measured Llama 3.1 8B on one L4 (data/measured.json): 64 at once inside the normal limits."""
    # The conversation is as long as its own request, which is what the site sends unless the seller says more.
    best = match(client, chat, model_id="llama-3.1-8b", users_at_peak=20, bits=16, context_tokens=1250).json()["options"][0]
    assert [(g["chip_id"], g["count"]) for g in best["gpus"]] == [("L4", 1)]
    assert "Our own load test" in best["evidence"]["note"] and "NVIDIA" not in best["evidence"]["note"]
    assert best["evidence"]["source_url"].endswith("docs/measurements.md")


def test_mixed_plan_sums_physical_gpus(client, chat):
    best = match(client, chat, input_tokens=2000, output_tokens=500).json()["options"][0]
    assert {g["shape"] for g in best["gpus"]} == {1, 2}
    assert best["per_hour"] == sum(g["count"] * CHIPS[g["chip_id"]]["price_per_hour"] for g in best["gpus"])
    assert best["evidence"]["kind"] == "calculated"
    assert "specifications" in best["evidence"]["note"]
    assert "NVIDIA" in best["evidence"]["note"]


def test_a_tiny_request_still_needs_a_gpu(client, chat):
    response = match(client, chat, users_at_peak=1, model_id="qwen2.5:0.5b", input_tokens=1,
                     output_tokens=1, context_tokens=2)
    assert response.status_code == 200, response.text
    best = response.json()["options"][0]
    assert sum(g["count"] for g in best["gpus"]) == 1
    assert best["per_hour"] > 0
