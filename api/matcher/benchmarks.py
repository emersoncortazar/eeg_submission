"""Published NIM 1.8.0 results for a complete GPU group, not for each GPU in it."""
import json
from pathlib import Path

_DATA = Path(__file__).resolve().parents[2] / "data" / "benchmarks.json"


def _index():
    groups = {}
    for row in json.loads(_DATA.read_text(encoding="utf-8"))["benchmarks"]:
        key = (row["model_id"], row["chip_id"], row["gpu_memory_gb"], row["gpu_count"],
               row["precision"], row["input_tokens"], row["output_tokens"])
        groups.setdefault(key, []).append(row)
    return groups


_GROUPS = _index()


def best_observation(*, model_id, chip, gpu_count, precision, input_tokens, output_tokens,
                     first_token_s, ms_per_token):
    """Return the fastest published row for this exact setup within both latency limits."""
    key = (model_id, chip["id"], chip.get("memory_gb"), gpu_count, precision,
           input_tokens, output_tokens)
    eligible = (r for r in _GROUPS.get(key, ())
                if r["ttft_ms"] <= 1000 * first_token_s and r["itl_ms"] <= ms_per_token)
    return max(eligible, key=lambda row: row["tokens_per_s"], default=None)
