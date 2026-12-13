"""Sizing only. The published catalog has no connection to inventory."""
import json
from dataclasses import asdict, replace
from math import ceil, fsum

from pulp import PulpSolverError

from .. import settings
from ..common import Fail
from .benchmarks import catalog_units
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


def _quote(row, units, chips, w, spec):
    """Translate optimizer units into billable GPUs and explain the actual assignments."""
    gpus, details = [], []
    counts, measured = {}, {}
    formula = proxy = False
    for key, groups in row["counts"].items():
        unit = units[key]
        gpu, width = unit.get("gpu_id", key), unit.get("shape", 1)
        count = groups * width
        counts[gpu] = counts.get(gpu, 0) + count
        gpus.append(dict(chip_id=gpu, chip=chips[gpu]["name"], count=count, shape=width))
        details.append(f"{count} x {gpu} at ${chips[gpu]['price_per_hour']:.2f} per GPU-hour")
        if width > 1:
            details.append(f"Each group runs one model copy on {width} GPUs together.")
        for bucket, r in row["sources"][key]:
            if r is None:
                formula = True
                continue
            prompt, reply = r["input_tokens"], r["output_tokens"]
            proxy |= (prompt, reply) != (bucket.input_tokens, bucket.output_tokens)
            measured[gpu, width, prompt, reply] = r

    evidence = dict(kind="calculated", note="GPU specifications and estimated batching speed")
    if measured:
        sources = []
        for (gpu, width, prompt, reply), r in measured.items():
            setup = f"{width} x {gpu} {r['precision'].upper()}"
            if setup not in sources:
                sources.append(setup)
            details.append(f"{setup}, {prompt} input and {reply} output tokens at {r['concurrency']} concurrent requests. "
                           f"{r['ttft_ms']} ms to first token, {r['itl_ms']} ms between tokens. "
                           f"{r['tokens_per_s']} output tokens/s / {reply} = {r['tokens_per_s']/reply:.3f} requests/s per group.")
        source = next(iter(measured.values()))
        ours = [r for r in measured.values() if r.get("measured_by")]
        who = (f"Our own load test ({ours[0]['engine']}, {ours[0]['date_read']})" if len(ours) == len(measured)
               else f"NVIDIA NIM {source['nim_version']} tests" if not ours else "NVIDIA NIM tests and our own load test")
        note = f"{who} of {spec['name']} on " + ", ".join(sources)
        if proxy:
            note += " using larger test requests for some sizes"
        if formula:
            note += " plus estimates from GPU specifications"
        evidence = dict(kind="calculated" if proxy or formula else "measured" if len(ours) == len(measured) else "published",
                        note=note, source_url=source["source_url"])
    details.extend(chips[gpu]["price_note"] for gpu in counts if chips[gpu].get("price_note"))
    details.append(evidence["note"])
    cost = prices(counts, {k: chips[k]["price_per_hour"] for k in counts}, w.periods)
    return gpus, cost, evidence, details


def list_match(body):
    w, spec = read_form(body)
    chips = {c["id"]: c for c in CATALOG["chips"]
             if not c["needs_source"] and c["source_url"] and c["date_read"]
             and c.get("sold_in", 1) == 1      # B200 is listed only in machines of 8: priced, but never sized one at a time
             and all((c[k] or 0) > 0 for k in ("memory_gb", "mem_bandwidth_gbps",
                                                "compute_tflops", "price_per_hour"))}
    sizes = {(s.input_tokens, s.output_tokens) for s in make_slices(w)}
    units = {u["id"]: u for u in catalog_units(w, chips.values(), sizes)}
    try:
        limits = _sizing_limits(w, spec, units)
        rows = build_options(w, spec, list(units.values()), limits, include_sources=True)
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
        "Simplest": "Lowest estimated cost using one GPU setup.",
        "Faster": f"Targets a first token within {w.first_token_s/2:g} s and later tokens within {w.ms_per_token/2:g} ms.",
    }
    options = []
    for row in rows:
        label, counts = row["label"], row["counts"]
        gpus, cost, evidence, details = _quote(row, units, chips, w, spec)
        if w.budget_per_month is not None and cost["per_month"] > w.budget_per_month:
            continue
        options.append(dict(label=label, evidence=evidence, gpus=gpus, model_id=w.model_id, available=None,
                            free_from=None, ms_per_token=None, rests_on=NOTE, working=details,
                            reason=" ".join(filter(None, (reasons[label], cheaper_ruled_out(w, spec, units, counts) if label == "Recommended" else ""))), **cost))
    if not options:
        raise Fail(409, "The cheapest plan exceeds the monthly budget.", "over_budget")
    return dict(form=asdict(w), memory=memory, options=options, questions=[], by_habit=None,
                assumptions=["Uses single-GPU list rates for each GPU. No volume discounts assumed.",
                             "GPU counts are estimates. For NVIDIA tests we assume FP8 at 8 bits and BF16 at 16 bits."],
                working=[f"One request per user every {settings.SECONDS_BETWEEN_REQUESTS} seconds.",
                         f"GPUs sized to run at {settings.CAPACITY_USED:.0%} of what they can carry.",
                         f"Monthly cost uses {settings.HOURS_PER_MONTH} hours.",
                         f"Term cost uses {w.periods * settings.PERIOD_MINUTES} minutes.",
                         CATALOG["price_source_url"]])
