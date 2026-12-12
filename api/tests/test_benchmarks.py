"""NVIDIA NIM 1.8.0 data checks. No model downloads or external calls."""
import json
from collections import Counter
from datetime import date
from math import isfinite
from pathlib import Path

import pytest

from api.matcher.benchmarks import best_observation

DATA = Path(__file__).resolve().parents[2] / "data"
SOURCE = "https://docs.nvidia.com/nim/benchmarking/llm/1.0.0/performance.html"


def test_nim_source_and_coverage():
    rows = json.loads((DATA / "benchmarks.json").read_text())["benchmarks"]
    models = {r["id"] for r in json.loads((DATA / "models.json").read_text())["models"]}
    seen = set()
    setups = Counter()
    for r in rows:
        assert r["source_url"] == SOURCE and r["nim_version"] == "1.8.0"
        assert date.fromisoformat(r["date_read"]) == date(2026, 12, 12)
        assert r["model_id"] in models and r["precision"] in {"fp8", "bf16"}
        for key in ("gpu_count", "gpu_memory_gb", "input_tokens", "output_tokens", "concurrency"):
            assert type(r[key]) is int and r[key] > 0
        for key in ("ttft_ms", "itl_ms", "tokens_per_s"):
            assert isfinite(r[key]) and r[key] > 0
        setup = (r["model_id"], r["chip_id"], r["gpu_count"], r["gpu_memory_gb"])
        setups[setup] += 1
        key = (*setup, r["precision"], r["input_tokens"], r["output_tokens"], r["concurrency"])
        assert key not in seen
        seen.add(key)
    assert len({key[:-1] for key in seen}) == 40
    assert setups == {
        ("llama-3.3-70b", "H100", 2, 80): 39, ("llama-3.3-70b", "H200", 2, 141): 48,
        ("llama-3.3-70b", "H100", 4, 80): 48, ("llama-3.3-70b", "A100", 8, 80): 36,
        ("llama-3.1-8b", "H100", 1, 80): 48, ("llama-3.1-8b", "H200", 1, 141): 48,
        ("llama-3.1-8b", "L40S", 1, 48): 40,
    }


def observation(**overrides):
    query = dict(model_id="llama-3.3-70b", chip={"id": "H200", "memory_gb": 141},
                 gpu_count=2, precision="fp8", input_tokens=1000, output_tokens=1000,
                 first_token_s=2, ms_per_token=35)
    return best_observation(**(query | overrides))


def test_fastest_eligible_h200_observation():
    row = observation()
    assert (row["concurrency"], row["ttft_ms"], row["itl_ms"]) == (100, 332.18, 30.22)
    assert row["tokens_per_s"] == 3273.32
    assert observation(first_token_s=0.30)["concurrency"] == 50
    assert observation(ms_per_token=25)["concurrency"] == 50
    assert observation(precision="bf16")["tokens_per_s"] == 3252.32


@pytest.mark.parametrize("change", [
    {"gpu_count": 1}, {"output_tokens": 250}, {"input_tokens": 500},
    {"model_id": "qwen2.5-14b"}, {"precision": "fp16"},
    {"first_token_s": 0.01}, {"ms_per_token": 1},
])
def test_no_exact_observation(change):
    assert observation(**change) is None


def test_a100_memory_variant_must_match():
    query = dict(precision="bf16", gpu_count=8)
    assert observation(chip={"id": "A100", "memory_gb": 80}, **query) is not None
    assert observation(chip={"id": "A100", "memory_gb": 40}, **query) is None
