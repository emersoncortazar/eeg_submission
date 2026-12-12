"""tools/fill_chips.py fills only blanks, with a source for each. The numbers here are test inputs only."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent.parent / "tools"))
import fill_chips  # noqa: E402


def test_fills_only_blanks_and_flags_each_for_an_eye_check():
    chips = {"chips": [{"id": "T4", "memory_gb": 16, "mem_bandwidth_gbps": None, "compute_tflops": None}]}
    specs = [{"gpu": "T4", "field": "memory_gb", "value": 99, "source_url": "https://w/x", "read_at": "t"},
             {"gpu": "T4", "field": "mem_bandwidth_gbps", "value": 300, "source_url": "https://w/x", "read_at": "t"},
             {"gpu": "T4", "field": "compute_tflops", "value": 65, "source_url": None, "read_at": "t"},
             {"gpu": "Nope", "field": "memory_gb", "value": 1, "source_url": "https://w/x", "read_at": "t"}]
    done = fill_chips.fill(chips, specs)
    t4 = chips["chips"][0]
    assert len(done) == 1
    assert t4["memory_gb"] == 16                        # already there: kept
    assert t4["mem_bandwidth_gbps"] == 300
    assert t4["compute_tflops"] is None                 # no source: left blank
    assert t4["sources"]["mem_bandwidth_gbps"] == {"url": "https://w/x", "read_at": "t"}
    assert t4["needs_eye_check"] == ["mem_bandwidth_gbps"]
