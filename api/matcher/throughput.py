from math import isfinite

from .benchmarks import fastest
from .memory import fits, total_memory_gb
from .speed import speed
from .traffic import TrafficSlice
from .workload import Workload


def max_throughput(chip, model, bucket: TrafficSlice, target: Workload) -> float:
    return capacity_for(chip, model, bucket, target)[0]


def capacity_for(chip, model, bucket, target):
    """Return requests/s and the exact row behind them, if any."""
    capacity = chip.get("memory_gb")

    if capacity is None or not isfinite(capacity) or capacity <= 0:
        return 0.0, None

    context = max(
        target.context_tokens,
        bucket.input_tokens + bucket.output_tokens
    )

    limit = model.get("max_context")

    if limit is not None and context > limit:
        return 0.0, None

    if "tests" in chip:
        # None permits the one-GPU formula. An empty tuple rules this unit out.
        rows = chip["tests"].get((bucket.input_tokens, bucket.output_tokens), ())
        if rows is not None:
            row = _observation(chip, model, rows, target, context)
            # This throughput covers the whole group. Traffic already includes headroom.
            return (row["tokens_per_s"] / row["output_tokens"], row) if row else (0.0, None)

    return _estimate(chip, model, bucket, target, context), None


def _estimate(chip, model, bucket, target, context):
    capacity = chip["memory_gb"]
    # Check the existing batch sizes in order. Cache use and step time never shrink.
    best = 0.0

    for batch in (1, 2, 4, 8, 16, 32, 64, 128):

        needed = total_memory_gb(
            model["params_billion"] * 1e9,
            target.bits,
            batch,
            context,
            model["layers"],
            model["kv_heads"],
            model["head_dim"]
        )

        if not fits(capacity, needed):
            break

        result = speed(
            chip, model,
            bucket.input_tokens,
            bucket.output_tokens,
            batch,
            bits=target.bits,
            context_tokens=context
        )

        # A larger batch cannot speed up an individual prompt.
        if result is None or result["first_token_s"] > target.first_token_s:
            return 0.0

        if result["ms_per_token"] > target.ms_per_token:
            break

        best = max(best, result["requests_per_s"])

    return best


def _observation(chip, model, rows, target, context):
    """A test with too many simultaneous full contexts is not a capacity guarantee."""
    def fits_context(row):
        # A load test at least as long as this conversation already held that many of them at once: when memory ran
        # short the server queued, and the first-token time in the row shows it. The formula does not overrule it.
        if row["input_tokens"] + row["output_tokens"] >= context:
            return True
        memory = total_memory_gb(model["params_billion"] * 1e9, target.bits, row["concurrency"],
                                 context, model["layers"], model["kv_heads"], model["head_dim"])
        return fits(chip["memory_gb"] * chip["shape"], memory)

    return fastest((row for row in rows if fits_context(row)), target.first_token_s, target.ms_per_token)
