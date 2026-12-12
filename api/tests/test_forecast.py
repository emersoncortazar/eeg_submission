"""One case worked by hand.

Free to sell: 100, 100, 100, 100. Arrivals: 40 in week 2. A contract for 20 ends in week 0.
Deal A: 60 GPUs, 50% chance, weeks 1 to 3, no hold.
Deal B: 80 GPUs, 25% chance, weeks 2 to 3, no hold.

week 0: 100                                   = 100, no deals, range 100 to 100
week 1: 100 + 20 - 0.5*60                     = 90
        variance 0.25*3600 = 900, sd 30, 1.28*30 = 38.4  -> 51.6 to 128.4
week 2: 100 + 40 + 20 - 30 - 0.25*80          = 110
        variance 900 + 0.1875*6400 = 2100, sd 45.83, x1.28 = 58.66 -> 51.3 to 168.7
week 3: same as week 2
"""
from api.plan.forecast import (OpenDeal, expected_free, push_list, sell_out_week,
                               stop_promising)


def rows():
    deals = [OpenDeal(60, 0.5, 1, 3), OpenDeal(80, 0.25, 2, 3)]
    return expected_free([100] * 4, [0, 0, 40, 0], [20, 0, 0, 0], deals)


def test_worked_case():
    r = rows()
    assert [x["expected_free"] for x in r] == [100, 90, 110, 110]
    assert (r[0]["low"], r[0]["high"]) == (100, 100)
    assert (r[1]["low"], r[1]["high"]) == (51.6, 128.4)
    assert (r[2]["low"], r[2]["high"]) == (51.3, 168.7)
    assert [x["arrivals"] for x in r] == [0, 0, 40, 0]


def test_held_deal_is_not_subtracted_twice():
    # 10 free after a hold of 30 was already taken out. 40% chance of closing.
    # Expected free = 10 + 0.6 * 30 = 28.
    r = expected_free([10], [0], [0], [OpenDeal(30, 0.4, 0, 0, held=True)])
    assert r[0]["expected_free"] == 28


def test_sell_out_and_lists():
    a = expected_free([50, 20, 0, 0], [0] * 4, [0] * 4, [])
    b = expected_free([500] * 4, [0] * 4, [0] * 4, [])
    assert sell_out_week(a) == 2
    assert sell_out_week(b) is None
    assert push_list({"A": a, "B": b}, top=1) == ["B"]
    assert stop_promising({"A": a, "B": b}) == [("A", 2)]


def test_half_a_machine_is_not_rounded_away():
    # One machine, held in full by a deal with a 50% chance: 0.5 expected free, and not sold out.
    r = expected_free([0], [0], [0], [OpenDeal(1, 0.5, 0, 0, held=True)])
    assert r[0]["expected_free"] == 0.5 and sell_out_week(r) is None
