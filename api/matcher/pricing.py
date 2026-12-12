from decimal import Decimal, ROUND_HALF_UP
from math import isfinite

from .. import settings
from .options import partner_options


def prices(counts, rates, periods):
    hourly = Decimal("0")
    for key, count in counts.items():
        rate = rates.get(key)
        if rate is None or not isfinite(rate) or rate < 0:
            return dict(per_hour=None, per_month=None, for_term=None)
        hourly += Decimal(str(rate)) * count

    def dollars(value):
        return float(value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))

    minutes = periods * settings.PERIOD_MINUTES
    return {
        "per_hour": dollars(hourly),
        "per_month": dollars(hourly * settings.HOURS_PER_MONTH),
        "for_term": dollars(hourly * minutes / 60),
    }


def priced_options(work, model, chips, who):
    rates = {c["id"]: c.get("price_per_hour") for c in chips}
    rows = partner_options(work, model, chips, who, explain=True)
    return [dict(row, **prices(row["counts"], rates, work.periods)) for row in rows]
