"""The six memory tests from the plan. These must keep passing."""
from api.matcher.memory import (fill, fits, kv_memory_gb, model_memory_gb,
                                shape_needed, total_memory_gb)

L4, L40S = 24, 48
DEMO = dict(params=8e9, users=20, tokens=4000, layers=32, kv_heads=8, head_dim=128)


def test_70b_at_16_bit():
    assert round(model_memory_gb(70e9, 2), 1) == 168.0


def test_kv_100_users():
    assert round(kv_memory_gb(100, 8000, 80, 8, 128, 2), 1) == 262.1


def test_8b_at_16_bit():
    assert round(model_memory_gb(8e9, 2), 1) == 19.2


def test_kv_demo():
    assert round(kv_memory_gb(20, 4000, 32, 8, 128, 2), 1) == 10.5


def test_demo_total_16_bit():
    total = total_memory_gb(bits=16, **DEMO)
    assert round(total, 1) == 29.7
    assert not fits(L4, total)
    assert fits(L40S, total)
    assert round(100 * fill(L40S, total)) == 62


def test_demo_total_8_bit():
    total = total_memory_gb(bits=8, **DEMO)
    assert round(total, 1) == 20.1
    assert fits(L4, total)
    assert round(100 * fill(L4, total)) == 84


def test_shape():
    assert shape_needed(48, 29.7) == 1
    assert shape_needed(80, 168 + 262.1) == 8      # 430.1 / 72 = 5.97, so 6, rounded up to 8
    assert shape_needed(16, 430.1) is None
