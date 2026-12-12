"""The plan, from the real machines and the real deals. Empty lists when there are none."""
from fastapi import APIRouter, Depends

from .. import db
from ..capacity.routes import OPEN, can_serve, expire, label, machines, placed
from ..agents.registry import is_up
from ..common import PERIOD, viewer, iso, now, period_start
from .forecast import OpenDeal, expected_free, idle_gpu_weeks, sell_out_week

router = APIRouter()


@router.get("/plan")
def plan(periods: int = 12, at_desk: bool = Depends(viewer)):
    periods = max(1, min(periods, 52))
    con = db.connect()
    expire(con)
    first = period_start(now())
    starts = [iso(first + i * PERIOD) for i in range(periods + 1)]
    chips = []
    for m in machines(con):
        if not can_serve(m):
            continue          # a browser tab with no model cannot take a deal, so it is not capacity
        up = is_up(m)
        # What is firmly free: the machine minus everything placed on it. Open deals are placed
        # in full, so each one is marked held and only its chance of falling through is added back.
        base = [max(0, m["gpus"] - sum(p["gpus"] for p in placed(con, m["id"], starts[i], starts[i + 1]))) if up else 0
                for i in range(periods)]
        open_deals = []
        if up:
            for r in con.execute(
                    f"SELECT d.count, d.chance, p.start, p.end FROM placements p JOIN deals d ON d.id = p.ref_id"
                    f" WHERE p.machine_id = ? AND p.kind = 'hold' AND d.status IN {OPEN}", (m["id"],)):
                on = [i for i in range(periods) if r["start"] < starts[i + 1] and r["end"] > starts[i]]
                if on:
                    open_deals.append(OpenDeal(r["count"], r["chance"], on[0], on[-1], held=True))
        rows = expected_free(base, [0] * periods, [0] * periods, open_deals)
        out = sell_out_week(rows)
        chips.append({"chip": label(m), "up": up, "idle": idle_gpu_weeks(rows), "open_deals": len(open_deals),
                      "periods": [{"period": starts[i], **r} for i, r in enumerate(rows)],
                      "sell_out_week": starts[out] if out is not None and up else None})
    by_partner = [dict(r) for r in con.execute(
        f"SELECT COALESCE(p.name, d.seller_name) partner, SUM(d.count) open_gpus,"
        f" ROUND(SUM(d.count * d.chance), 1) expected_gpus FROM deals d LEFT JOIN partners p ON p.id = d.partner_id"
        f" WHERE d.status IN {OPEN} GROUP BY 1 ORDER BY 2 DESC")]
    con.close()
    if not at_desk and by_partner:       # a visitor sees the total, never who the partners are
        by_partner = [{"partner": "All partners", "open_gpus": sum(p["open_gpus"] for p in by_partner),
                       "expected_gpus": round(sum(p["expected_gpus"] for p in by_partner), 1)}]
    busy = any(c["open_deals"] for c in chips)
    push = [{"chip": c["chip"], "why": f"Expected free for about {c['idle']} of the next {periods} periods."}
            for c in sorted(chips, key=lambda c: -c["idle"])[:3] if c["up"]] if busy else []
    stop = [{"chip": c["chip"], "why": "Expected to be fully taken in this time.", "from": c["sell_out_week"]}
            for c in sorted((c for c in chips if c["sell_out_week"]), key=lambda c: c["sell_out_week"])]
    return {"last_updated": iso(now()), "chips": chips, "push": push, "stop_promising": stop, "by_partner": by_partner}


@router.get("/calibration")
def calibration():
    # A correction factor needs a chip with both published specs and our own measurement,
    # and a speed estimate to compare with. Neither exists yet, so there are none.
    return {"chips": []}
