from math import isfinite

from .memory import fits, total_memory_gb
from .speed import speed
from .traffic import TrafficSlice
from .workload import Workload


def max_throughput(chip, model, bucket: TrafficSlice, target: Workload) -> float:

    capacity = chip.get("memory_gb")

    if capacity is None or not isfinite(capacity) or capacity <= 0:
        return 0.0

    context = max(
        target.context_tokens,
        bucket.input_tokens + bucket.output_tokens
    )

    limit = model.get("max_context")

    if limit is not None and context > limit:
        return 0.0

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
