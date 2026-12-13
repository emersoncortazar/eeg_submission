"""Why the cheaper GPUs were not picked, in one plain sentence. Uses the same checks as the sizing itself."""
from math import ceil, fsum

from .memory import fits, total_memory_gb
from .throughput import max_throughput
from .traffic import make_slices


def _list(names: list[str]) -> str:
    return names[0] if len(names) == 1 else ", ".join(names[:-1]) + " and " + names[-1]


def cheaper_ruled_out(w, spec, chips: dict, counts: dict) -> str:
    """Looks at each GPU type that costs less an hour than the cheapest one in the plan."""
    price = {k: c["price_per_hour"] for k, c in chips.items()}
    each = {k: price[k] / c.get("shape", 1) for k, c in chips.items()}
    floor = min(each[k] for k in counts)
    total = sum(price[k] * n for k, n in counts.items())
    small, slow, many = [], [], []
    slices = list(make_slices(w))
    for key, c in sorted(chips.items(), key=lambda x: price[x[0]]):
        if each[key] >= floor:
            continue
        width = c.get("shape", 1)
        rates = [max_throughput(c, spec, s, w) for s in slices]
        if all(r > 0 for r in rates):
            need = ceil(fsum(s.requests_per_s / r for s, r in zip(slices, rates)))
            if need * price[key] > total:
                many.append(f"{need * width} x {c['name']}")
            continue
        if "tests" in c:
            # A missing size or a failed group limit need not mean a single GPU is too slow.
            continue
        one_user = total_memory_gb(spec["params_billion"] * 1e9, w.bits, 1, w.context_tokens, spec["layers"], spec["kv_heads"], spec["head_dim"])
        (slow if fits(c["memory_gb"], one_user) else small).append(c["name"])
    said = []
    if small:
        said.append(f"{_list(small)} cost{'s' if len(small) == 1 else ''} less but {'does' if len(small) == 1 else 'do'} not have enough memory.")
    if slow:
        said.append(f"{_list(slow)} cost{'s' if len(slow) == 1 else ''} less but {'is' if len(slow) == 1 else 'are'} too slow for the longer requests.")
    if many:
        said.append(f"You would need {' or '.join(many)}, which costs more.")
    return " ".join(said)
