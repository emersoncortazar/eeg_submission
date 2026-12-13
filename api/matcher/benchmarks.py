"""Load-test results for a complete GPU group, not for each GPU in it.

Two files, one row shape: data/benchmarks.json is NVIDIA's published NIM 1.8.0 tables; data/measured.json is tests the
team ran itself with tools/bench_gpu.py (those rows carry `measured_by`)."""
import json
from pathlib import Path

_DATA = Path(__file__).resolve().parents[2] / "data" / "benchmarks.json"
_MEASURED = _DATA.with_name("measured.json")


def _index():
    groups = {}
    rows = json.loads(_DATA.read_text(encoding="utf-8"))["benchmarks"]
    if _MEASURED.exists():
        rows = rows + json.loads(_MEASURED.read_text(encoding="utf-8"))["benchmarks"]
    for row in rows:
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
    return fastest(_GROUPS.get(key, ()), first_token_s, ms_per_token)


def fastest(rows, first_token_s, ms_per_token):
    """Each sweep has one fixed reply length, so maximizing tokens/s also maximizes requests/s."""
    eligible = (r for r in rows
                if r["ttft_ms"] <= 1000 * first_token_s and r["itl_ms"] <= ms_per_token)
    return max(eligible, key=lambda row: row["tokens_per_s"], default=None)


def catalog_units(work, chips, sizes):
    """Give the solver whole tested setups. Only Lightning uses these internal IDs and prices."""
    precision = {8: "fp8", 16: "bf16"}.get(work.bits)
    for chip in chips:
        gpu = chip["id"]
        sweeps = {}
        for (mid, name, gb, width, fmt, prompt, reply), rows in _GROUPS.items():
            if (mid, name, gb, fmt) == (work.model_id, gpu, chip["memory_gb"], precision):
                sweeps.setdefault(width, {})[prompt, reply] = rows
        if not sweeps:
            yield chip
            continue

        # A larger prompt cannot make up for a smaller reply, or vice versa.
        # Choose the smallest surplus before checking latency. Never substitute
        # over a full context of extra work (e.g. 20k/2k for a 2k/1k request).
        by_width = {}
        for size in sizes:
            covered = False
            for width, tables in sweeps.items():
                candidates = (p for p in tables if p[0] >= size[0] and p[1] >= size[1])
                nearest = min(candidates, key=lambda p: (sum(p), p), default=None)
                # A conversation is now as long as its own request, so the allowance for a larger test keeps its old floor.
                if nearest is not None and sum(nearest) - sum(size) <= max(work.context_tokens, 4000):
                    by_width.setdefault(width, {})[size] = tables[nearest]
                    covered = True
            if not covered:
                # No test covers this size. Only the existing one-GPU formula may fill the gap.
                by_width.setdefault(1, {})[size] = None

        for width, tests in sorted(by_width.items()):
            yield dict(chip, id=f"{gpu}@{width}", gpu_id=gpu, shape=width, tests=tests,
                       price_per_hour=width * chip["price_per_hour"])
