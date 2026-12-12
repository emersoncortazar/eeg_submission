"""Memory math. GB means 10^9 bytes throughout."""
import math

from .. import settings

BYTES_PER_NUMBER = {16: 2.0, 8: 1.0, 4: 0.5}
SHAPES = (1, 2, 4, 8)


def model_memory_gb(params: float, bytes_per_number: float) -> float:
    """Memory for the model itself, with the serving software's overhead."""
    return params * bytes_per_number * settings.SERVING_OVERHEAD / 1e9


def kv_memory_gb(users: int, tokens: int, layers: int, kv_heads: int,
                 head_dim: int, bytes_per_number: float = 2) -> float:
    """Memory the ongoing conversations hold. Stays 16-bit whatever the model uses."""
    return 2 * users * tokens * layers * kv_heads * head_dim * bytes_per_number / 1e9


def total_memory_gb(params: float, bits: int, users: int, tokens: int,
                    layers: int, kv_heads: int, head_dim: int) -> float:
    return (model_memory_gb(params, BYTES_PER_NUMBER[bits])
            + kv_memory_gb(users, tokens, layers, kv_heads, head_dim))


def fits(chip_memory_gb: float, total_gb: float) -> bool:
    return total_gb <= settings.FILL_LIMIT * chip_memory_gb


def fill(chip_memory_gb: float, total_gb: float) -> float:
    return total_gb / chip_memory_gb


def shape_needed(chip_memory_gb: float, total_gb: float) -> int | None:
    """How many chips of this type one copy needs together: 1, 2, 4 or 8.

    None when even 8 together are not enough.
    """
    n = math.ceil(total_gb / (settings.FILL_LIMIT * chip_memory_gb))
    for s in SHAPES:
        if n <= s:
            return s
    return None
