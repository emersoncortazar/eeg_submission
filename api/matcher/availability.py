from ..capacity.routes import allocable
from ..common import Fail
from .optimizer import optimize
from .workload import Workload


def available_counts(work: Workload, who: dict) -> dict[str, int]:
    """Get availability for the verified partner."""
    if not who or not who.get("id"):
        raise Fail(401, "Open your partner link first.", "bad_link")

    data = allocable(
        start=work.start,
        periods=work.periods,
        who=who
    )

    return {
        row["chip"]: row["can_offer"]
        for row in data["chips"]
    }


def optimize_for_partner(work, model, chips, who):
    counts = available_counts(work, who)
    return optimize(work, model, chips, counts)
