from math import isfinite

from .. import settings
from .memory import BYTES_PER_NUMBER, kv_memory_gb


def speed(chip, model, input_tokens, output_tokens, batch, *,
          bits=16, context_tokens=None):

    bandwidth = chip.get("mem_bandwidth_gbps")
    tflops = chip.get("compute_tflops")

    for value in (bandwidth, tflops):
        if value is None or not isfinite(value) or value <= 0:
            return None

    if min(batch, input_tokens, output_tokens) < 1:
        raise ValueError("Batch size and token counts must be positive.")

    params = model["params_billion"] * 1e9
    weights_gb = params * BYTES_PER_NUMBER[bits] / 1e9

    context = max(context_tokens or 0, input_tokens + output_tokens)

    cache_gb = kv_memory_gb(
        batch,
        context,
        model["layers"],
        model["kv_heads"],
        model["head_dim"]
    )

    read_s = (weights_gb + cache_gb) / (bandwidth * settings.EFF_MEM)

    compute_s = 2 * params * batch / (
        tflops * 1e12 * settings.EFF_COMPUTE
    )

    step_s = max(read_s, compute_s)
    first_s = input_tokens * compute_s

    return {
        "first_token_s": first_s,
        "ms_per_token": step_s * 1000,
        "requests_per_s": batch / (first_s + output_tokens * step_s),
        "tag": "calculated",
    }