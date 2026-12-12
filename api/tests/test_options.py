"""T13 exercises. Every GPU and price here stays inside these tests."""
import pytest

from api import db
from api.common import Fail, PERIOD, iso, now, parse, period_start
from api.matcher.options import build_options, partner_options
from api.matcher.workload import Workload


@pytest.fixture(autouse=True)
def fixed_traffic(monkeypatch):
    """These tests are about which options are offered, so they pin the traffic they were written for:
    one request every 30 seconds with 30% on top. The real settings are tested in test_parsed_match."""
    from api import settings
    monkeypatch.setattr(settings, "SECONDS_BETWEEN_REQUESTS", 30)
    monkeypatch.setattr(settings, "CAPACITY_USED", 1 / 1.3)


@pytest.fixture
def example():
    # Long replies keep the mixed plan and the faster plan distinct under continuous batching.
    work = Workload(
        kind="chat", model_id="open-8b", bits=16, users_at_peak=30,
        input_tokens=1000, output_tokens=1500, context_tokens=4000,
        ms_per_token=100, first_token_s=2,
        start=iso(period_start(now()) + 2 * PERIOD), periods=2,
    )
    model = {"params_billion": 8, "layers": 32, "kv_heads": 8, "head_dim": 128}
    spec = {"memory_gb": 48, "mem_bandwidth_gbps": 1000, "compute_tflops": 100}
    chips = [dict(spec, id="A", price_per_hour=2), dict(spec, id="B", price_per_hour=3)]
    return work, model, chips


def test_three_options_and_busy_alternative(example):
    work, model, chips = example
    rows = build_options(work, model, chips, {"A": 1, "B": 8}, allowance={"A": 4, "B": 8})
    assert [(r["label"], r["counts"], r["available"]) for r in rows] == [
        ("Recommended", {"A": 1, "B": 3}, True),
        ("Simplest", {"B": 4}, True),
        ("Faster", {"A": 1, "B": 5}, True),
        ("Best fit, not free", {"A": 4}, False),
    ]
    assert (work.first_token_s, work.ms_per_token) == (2, 100)


def test_only_show_feasible_choices(example):
    rows = build_options(*example, {"A": 1, "B": 4})
    assert [r["label"] for r in rows] == ["Recommended", "Simplest"]
    assert build_options(*example, {"A": 1, "B": 2}) == []


def test_sold_out_is_never_quoted_as_free(example):
    rows = build_options(*example, {"A": 0}, allowance={"A": 4, "B": 8})
    assert rows == [{"label": "Best fit, not free", "counts": {"A": 4}, "available": False}]
    assert build_options(*example, {}, allowance={"A": 4}) == []


def test_partner_counts_with_a_booking_in_the_second_period(client, example):
    work, model, chips = example
    start = parse(work.start)
    with db.transaction() as con:
        con.execute("INSERT INTO machines (id, chip_id, gpus) VALUES (1,'A',4),(2,'B',4)")
        con.execute("INSERT INTO allocations VALUES (1,'A',4),(1,'B',4),(2,'A',1)")
        con.execute(
            "INSERT INTO placements (machine_id, gpus, kind, start, end) VALUES (1,3,'task',?,?)",
            (iso(start + PERIOD), iso(start + 2 * PERIOD)),
        )
    rows = partner_options(work, model, chips, {"id": 1})
    assert rows[0] == {"label": "Recommended", "counts": {"A": 1, "B": 3}, "available": True}
    assert rows[-1] == {"label": "Best fit, not free", "counts": {"A": 4}, "available": False}
    assert partner_options(work, model, chips, {"id": 2}) == []
    with pytest.raises(Fail) as error:
        partner_options(work, model, chips, None)
    assert error.value.status == 401


def test_reasons(client, example):
    with db.transaction() as con:
        con.execute("INSERT INTO machines (chip_id, gpus) VALUES ('A',1),('B',8)")
        con.execute("INSERT INTO allocations VALUES (1,'A',4),(1,'B',8),(2,'B',8),(3,'A',1),(3,'B',8)")

    rows = partner_options(*example, {"id": 1}, explain=True)
    print()
    for row in rows:
        print(row["label"], row["reason"])
    best, simple, fast, busy = rows
    assert "only 1" in best["reason"] and "4 A GPUs" in busy["reason"]
    assert "one GPU type" in simple["reason"]
    assert "1 s" in fast["reason"] and "50 ms" in fast["reason"]

    outside = partner_options(*example, {"id": 2}, explain=True)
    capped = partner_options(*example, {"id": 3}, explain=True)
    assert "outside your allocation" in outside[0]["reason"]
    assert "remaining allocation" in capped[0]["reason"]


def test_cheaper_but_too_small(client, example):
    work, model, chips = example
    chips[0]["memory_gb"] = 1
    with db.transaction() as con:
        con.execute("INSERT INTO machines (chip_id, gpus) VALUES ('B',8)")
        con.execute("INSERT INTO allocations VALUES (1,'B',8)")
    rows = partner_options(work, model, chips, {"id": 1}, explain=True)
    assert "lowest-cost available" in rows[0]["reason"]


def test_no_stock(client, example):
    with db.transaction() as con:
        con.execute("INSERT INTO machines (chip_id, gpus) VALUES ('B',8)")
        con.execute("INSERT INTO allocations VALUES (1,'A',4),(1,'B',8)")
    rows = partner_options(*example, {"id": 1}, explain=True)
    assert "none can be booked" in rows[0]["reason"]
    assert rows[-1]["available"] is False


def test_priced_options(client, example, monkeypatch):
    from api import settings
    from api.matcher.pricing import priced_options

    monkeypatch.setattr(settings, "PERIOD_MINUTES", 10)
    with db.transaction() as con:
        con.execute("INSERT INTO machines (chip_id, gpus) VALUES ('A',1),('B',8)")
        con.execute("INSERT INTO allocations VALUES (1,'A',4),(1,'B',8)")

    rows = priced_options(*example, {"id": 1})
    print("\nOption                  Hour       Month       Term")
    for r in rows:
        print(f"{r['label']:<19} ${r['per_hour']:>6.2f} "
              f"${r['per_month']:>10,.2f} ${r['for_term']:>8.2f}")
    assert [(r["per_hour"], r["per_month"], r["for_term"]) for r in rows] == [
        (11, 7920, 3.67), (12, 8640, 4), (17, 12240, 5.67), (8, 5760, 2.67)
    ]
    assert rows[-1]["available"] is False
    assert all(r["reason"] for r in rows)


def test_missing_price():
    from api.matcher.pricing import prices

    result = prices({"A": 1, "B": 3}, {"A": 2, "B": None}, 2)
    assert all(value is None for value in result.values())
    assert prices({"A": 1}, {"A": 0}, 2)["per_hour"] == 0


def test_weekly_pricing(monkeypatch):
    from api import settings
    from api.matcher.pricing import prices

    monkeypatch.setattr(settings, "PERIOD_MINUTES", 10080)
    result = prices({"A": 1}, {"A": 1.005}, 2)
    assert result == dict(per_hour=1.01, per_month=723.60, for_term=337.68)
