"""T13. Compare plans for priced GPU inventory before formatting the cards.

These are internal candidates. Live machine placement uses the dispatcher.
A count here is a quote, never a reservation.
"""
from contextlib import closing
from dataclasses import replace
from decimal import Decimal

from .. import db
from ..capacity.routes import allocation_left
from .availability import available_counts
from .optimizer import solve


def _simplest(work, model, chips, available):
    """Compare the cost of each whole single-type plan."""
    singles = []
    for chip in chips:
        key = chip["id"]
        if available[key] < 1:
            continue
        plan = solve(work, model, [chip], available)
        if plan:
            cost = plan.counts[key] * Decimal(str(chip["price_per_hour"]))
            singles.append((cost, key, plan))
    # Break price ties by chip id for a consistent choice.
    return min(singles)[2] if singles else None


def build_options(work, model, chips, available, *, allowance=None, include_sources=False):
    """Keep each feasible role and its counts for the explanation and price steps.

    available comes from T12. A zero means none of that type can be offered now.
    A missing id is outside this partner's allocation and stays excluded.
    """
    eligible = [c for c in chips if c["id"] in available]
    options = []

    def add(label, plan, free=True):
        if plan:
            option = {"label": label, "counts": plan.counts, "available": free}
            if include_sources:
                option["sources"] = plan.sources
            options.append(option)

    best = solve(work, model, eligible, available)
    if best:
        add("Recommended", best)
        # A winner with just one type already wins the single-type comparison.
        single = best if len(best.counts) == 1 else _simplest(work, model, eligible, available)
        add("Simplest", single)

        # Halve both time limits on a copy. Keep the customer's original request.
        faster = replace(
            work,
            first_token_s=work.first_token_s / 2,
            ms_per_token=work.ms_per_token / 2,
        )
        add("Faster", solve(faster, model, eligible, available))

    # Relax only physical stock. The partner's remaining allowance still applies.
    if allowance is not None and any(
        allowance.get(c["id"], 0) > available[c["id"]] for c in eligible
    ):
        ideal = solve(work, model, eligible, allowance)
        if ideal and any(n > available[k] for k, n in ideal.counts.items()):
            add("Best fit, not free", ideal, free=False)

    return options


def partner_options(work, model, chips, who, *, explain=False):
    """Use the server-verified partner for both limits. Never accept limits from the form."""
    available = available_counts(work, who)
    with closing(db.connect()) as con:
        allowance = {
            c["id"]: allocation_left(con, who["id"], c["id"])
            for c in chips if c["id"] in available
        }
    rows = build_options(work, model, chips, available, allowance=allowance)
    if explain:
        from .explain import add_reasons
        return add_reasons(rows, work, model, chips, available, allowance)
    return rows
