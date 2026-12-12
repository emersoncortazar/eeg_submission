"""Sizing only. The published catalog has no connection to inventory."""
import json
from dataclasses import asdict, replace
from math import ceil, fsum

from pulp import PulpSolverError

from .. import settings
from ..common import Fail
from .live import DATA, read_form
from .memory import kv_memory_gb, model_memory_gb
from .options import build_options
from .pricing import prices
from .throughput import max_throughput
from .traffic import make_slices
from .why import cheaper_ruled_out

CATALOG = json.loads(DATA.with_name("chips.json").read_text())
NOTE = "Availability not connected. This is sizing and list price only."


def _sizing_limits(w, spec, chips):
    """Bound the solver by demand for each GPU type, never by invented stock."""
    limits = dict.fromkeys(chips, 0)
    faster = replace(w, first_token_s=w.first_token_s / 2, ms_per_token=w.ms_per_token / 2)
    for target in (w, faster):
        slices = list(make_slices(target))
        for key, chip in chips.items():
            # Even if all traffic this chip can serve went to it, this many would suffice.
            loads = []
            for part in slices:
                rate = max_throughput(chip, spec, part, target)
                if rate > 0:
                    loads.append(part.requests_per_s / rate)
            limits[key] = max(limits[key], ceil(fsum(loads)))
    return limits


def list_match(body):
    w, spec = read_form(body)
    chips = {c["id"]: c for c in CATALOG["chips"]
             if not c["needs_source"] and c["source_url"] and c["date_read"]
             and c.get("sold_in", 1) == 1      # B200 is listed only in machines of 8: priced, but never sized one at a time
             and all((c[k] or 0) > 0 for k in ("memory_gb", "mem_bandwidth_gbps",
                                                "compute_tflops", "price_per_hour"))}
    rates = {k: c["price_per_hour"] for k, c in chips.items()}
    try:
        limits = _sizing_limits(w, spec, chips)
        rows = build_options(w, spec, list(chips.values()), limits)
    except (RuntimeError, PulpSolverError):
        raise Fail(503, "Could not verify the lowest price. Try again.", "solver_busy")
    if not rows:
        raise Fail(409, "No priced GPU plan meets these targets. Try a longer response time.", "no_match")

    weights = model_memory_gb(spec["params_billion"] * 1e9, w.bits / 8)
    cache = kv_memory_gb(w.users_at_peak, w.context_tokens, spec["layers"], spec["kv_heads"], spec["head_dim"])
    memory = dict(model_gb=round(weights, 3), users_gb=round(cache, 3),
                  total_gb=round(weights + cache, 3), tag="calculated")
    reasons = {
        "Recommended": "Lowest estimated cost that meets the response targets.",
        "Simplest": "Lowest estimated cost using one GPU type.",
        "Faster": f"Targets a first token within {w.first_token_s/2:g} s and later tokens within {w.ms_per_token/2:g} ms.",
    }
    options = []
    for row in rows:
        label, counts = row["label"], row["counts"]
        cost = prices(counts, rates, w.periods)
        if w.budget_per_month is not None and cost["per_month"] > w.budget_per_month:
            continue
        gpus = [dict(chip_id=k, chip=chips[k]["name"], count=n) for k, n in counts.items()]
        details = [f"{n} x {k} at ${rates[k]:.2f} per GPU-hour" for k, n in counts.items()]
        options.append(dict(label=label, gpus=gpus, model_id=w.model_id, available=None,
                            free_from=None, ms_per_token=None, rests_on=NOTE, working=details,
                            reason=" ".join(filter(None, (reasons[label], cheaper_ruled_out(w, spec, chips, counts) if label == "Recommended" else ""))), **cost))
    if not options:
        raise Fail(409, "The cheapest plan exceeds the monthly budget.", "over_budget")
    return dict(form=asdict(w), memory=memory, options=options, questions=[], by_habit=None,
                assumptions=["Uses single-GPU list rates for each GPU. No volume discounts assumed.",
                             "Response times are estimated from published specifications."],
                working=[f"One request per user every {settings.SECONDS_BETWEEN_REQUESTS} seconds.",
                         f"GPUs sized to run at {settings.CAPACITY_USED:.0%} of what they can carry.",
                         f"Monthly cost uses {settings.HOURS_PER_MONTH} hours.",
                         f"Term cost uses {w.periods * settings.PERIOD_MINUTES} minutes.",
                         CATALOG["price_source_url"]])
