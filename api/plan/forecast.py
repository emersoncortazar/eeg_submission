"""The plan math. Pure functions, no database, so they can be checked by hand.

A week is an index 0..n-1 into the lists the caller passes in.

Two things to agree with whoever builds /capacity before wiring this up:
  1. If the weekly free counts already include machines that arrive and
     contracts that end, pass zeros for `arrivals` and `ending`, or they
     are counted twice.
  2. A deal with a live hold has its whole count taken out of free to sell
     already. Mark it held=True so only the chance it falls through is added back.
"""
import math
from dataclasses import dataclass

from .. import settings


@dataclass
class OpenDeal:
    count: int
    chance: float          # chance of closing, 0 to 1
    first_week: int        # first week index the deal is active
    last_week: int         # last week index the deal is active, inclusive
    held: bool = False

    def active(self, week: int) -> bool:
        return self.first_week <= week <= self.last_week


def _tidy(x: float):
    """One decimal place, so half a machine is not rounded away; whole numbers stay whole."""
    r = round(x, 1)
    return int(r) if r == int(r) else r


def expected_free(free: list[float], arrivals: list[float], ending: list[float],
                  deals: list[OpenDeal]) -> list[dict]:
    """One row per week: expected_free, low, high (the middle 80%), arrivals."""
    rows, arrived, ended = [], 0.0, 0.0
    for week, base in enumerate(free):
        arrived += arrivals[week]                 # arrivals up to and including this week
        expected, variance = base + arrived + ended, 0.0
        for d in deals:
            if not d.active(week):
                continue
            expected += (1 - d.chance) * d.count if d.held else -d.chance * d.count
            variance += d.chance * (1 - d.chance) * d.count ** 2
        spread = settings.RANGE_Z * math.sqrt(variance)
        rows.append({"expected_free": _tidy(expected), "low": _tidy(expected - spread),
                     "high": _tidy(expected + spread), "arrivals": _tidy(arrivals[week])})
        ended += ending[week]                     # contracts that end before the next week
    return rows


def sell_out_week(rows: list[dict]) -> int | None:
    """Index of the first week where expected free is zero or less."""
    for week, row in enumerate(rows):
        if row["expected_free"] <= 0:
            return week
    return None


def idle_gpu_weeks(rows: list[dict]) -> int:
    return sum(max(0, r["expected_free"]) for r in rows)


def push_list(rows_by_chip: dict[str, list[dict]], top: int = 3) -> list[str]:
    """Chips with the most expected idle GPU-weeks."""
    ranked = sorted(rows_by_chip, key=lambda c: idle_gpu_weeks(rows_by_chip[c]), reverse=True)
    return ranked[:top]


def stop_promising(rows_by_chip: dict[str, list[dict]]) -> list[tuple[str, int]]:
    """Chips that sell out, soonest first."""
    out = [(c, sell_out_week(r)) for c, r in rows_by_chip.items()]
    return sorted([x for x in out if x[1] is not None], key=lambda x: x[1])
