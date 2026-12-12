from types import SimpleNamespace

from api import db
from api.common import PERIOD, iso, now, period_start
from api.matcher.availability import available_counts


def test_partner_window(client):
    start = period_start(now()) + 2 * PERIOD
    work = SimpleNamespace(start=iso(start), periods=1)

    with db.transaction() as con:
        con.execute(
            "INSERT INTO machines (id, chip_id, gpus) "
            "VALUES (1,'A',4),(2,'B',4),(3,'C',4)"
        )
        con.execute(
            "INSERT INTO allocations VALUES "
            "(1,'A',1),(1,'B',4),(2,'C',4)"
        )
        con.execute(
            "INSERT INTO placements "
            "(machine_id, gpus, kind, start, end) "
            "VALUES (2,2,'task',?,?)",
            (iso(start + PERIOD), iso(start + 2 * PERIOD))
        )

    assert available_counts(work, {"id": 1}) == {"A": 1, "B": 4}

    work.periods = 2

    assert available_counts(work, {"id": 1}) == {"A": 1, "B": 2}
    assert available_counts(work, {"id": 2}) == {"C": 4}
