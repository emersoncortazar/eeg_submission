from collections import Counter
from math import ceil, isfinite
from typing import NamedTuple

import pulp as lp

from .throughput import capacity_for
from .traffic import TrafficSlice, make_slices


class Plan(NamedTuple):
    counts: dict[str, int]
    sources: dict[str, list[tuple[TrafficSlice, dict | None]]]


def optimize(work, model, chips, available):
    plan = solve(work, model, chips, available)
    return plan.counts if plan else None


def solve(work, model, chips, available):
    """Choose the lowest hourly cost that covers every slice."""

    buckets = Counter(make_slices(work))

    plan = lp.LpProblem("gpu_mix", lp.LpMinimize)

    assigned = {bucket: [] for bucket in buckets}
    allocations = {}
    choices = {}
    costs = []

    for j, chip in enumerate(chips):
        key = chip["id"]
        price = chip.get("price_per_hour")
        limit = available.get(key, 0)

        if limit < 1 or price is None or not isfinite(price) or price < 0:
            continue

        if key in allocations:
            raise ValueError(f"Duplicate chip id: {key}")

        count = plan.add_variable(
            f"gpus_{j}", 0, limit, cat=lp.LpInteger
        )

        costs.append(price * count)
        parts, assigned_here = [], []

        for i, (bucket, quantity) in enumerate(buckets.items()):

            rate, source = capacity_for(chip, model, bucket, work)

            if rate <= 0:
                continue

            take = plan.add_variable(
                f"slices_{i}_{j}", 0, quantity, cat=lp.LpInteger
            )

            assigned[bucket].append(take)
            choices[key, bucket] = take, source
            assigned_here.append(take)

            parts.append(
                take * (bucket.requests_per_s / rate)
            )

        load = lp.lpSum(parts)

        plan += load <= count
        # A tiny service time can fall below the solver tolerance. Any work still needs a unit.
        plan += lp.lpSum(assigned_here) <= sum(buckets.values()) * count

        allocations[key] = (count, load)

    for bucket, quantity in buckets.items():

        if not assigned[bucket]:
            return None

        plan += lp.lpSum(assigned[bucket]) == quantity

    plan += lp.lpSum(costs)

    try:
        from cbcbox import cbc_bin_path
    except ImportError:
        solver = lp.PULP_CBC_CMD(msg=False, timeLimit=1)
    else:
        solver = lp.COIN_CMD(
            path=cbc_bin_path(),
            msg=False,
            timeLimit=1
        )

    status = plan.solve(solver)

    if status == lp.LpStatusInfeasible:
        return None

    if (
        status != lp.LpStatusOptimal
        or plan.sol_status != lp.LpSolutionOptimal
    ):
        raise RuntimeError("Could not verify the cheapest GPU mix.")

    result = {}

    for key, (count, load) in allocations.items():
        needed = min(round(count.value()), ceil(load.value()))

        if needed:
            result[key] = needed

    # Explain only the request sizes the optimizer actually assigned to a setup.
    used = {key: [] for key in result}
    for (key, bucket), (take, source) in choices.items():
        if take.value() > 0.5:
            if key not in used:
                raise RuntimeError("The solver assigned work without a GPU.")
            used[key].append((bucket, source))
    return Plan(result, used)
