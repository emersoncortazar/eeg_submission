"""Explain priced GPU options using the same limits as the quote."""
from decimal import Decimal
from math import ceil, fsum, isfinite

from .optimizer import optimize
from .throughput import max_throughput
from .traffic import make_slices


def _cheaper(work, model, chips, chosen):
    # Bound each type by the work it can do, ignoring stock for comparison only.
    slices = list(make_slices(work))
    limits, prices = {}, {}
    for chip in chips:
        price = chip.get("price_per_hour")
        if price is None or not isfinite(price) or price < 0:
            continue
        key = chip["id"]
        prices[key] = Decimal(str(price))
        loads = []
        for part in slices:
            rate = max_throughput(chip, model, part, work)
            if rate > 0:
                loads.append(part.requests_per_s / rate)
        limits[key] = ceil(fsum(loads))

    def cost(plan):
        return sum(prices[k] * n for k, n in plan.items())

    try:
        other = optimize(work, model, chips, limits)
    except RuntimeError:
        return None  # Skip an unverified comparison.
    if other and cost(other) < cost(chosen):
        return other


def _limit(plan, names, free, allowance):
    for key, need in plan.items():
        if key not in free:
            return "uses a GPU type outside your allocation"
        if need > allowance[key]:
            return f"exceeds your remaining allocation for {names[key]}"
        if need > free[key]:
            noun = "GPU" if need == 1 else "GPUs"
            left = f"only {free[key]}" if free[key] else "none"
            return (f"needs {need} {names[key]} {noun}, but "
                    f"{left} can be booked for the full period")


def add_reasons(rows, work, model, chips, free, allowance):
    names = {c["id"]: c.get("name") or c["id"] for c in chips}
    reasons = {
        "Recommended": "This is the lowest-cost available plan that meets your targets.",
        "Simplest": "This is the lowest-cost plan that uses just one GPU type.",
        "Faster": (f"This plan targets a first token within {work.first_token_s / 2:g} s "
                   f"and each following token within {work.ms_per_token / 2:g} ms."),
    }
    for row in rows:
        if row["label"] == "Recommended":
            other = _cheaper(work, model, chips, row["counts"])
            why = _limit(other or {}, names, free, allowance)
            if why:
                reasons["Recommended"] = f"A cheaper plan {why}."
        if not row["available"]:
            why = _limit(row["counts"], names, free, allowance)
            reasons[row["label"]] = f"This plan {why}." if why else "This plan is unavailable."
    return [dict(row, reason=reasons[row["label"]]) for row in rows]
