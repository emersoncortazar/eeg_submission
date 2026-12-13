from api import db, settings
from api.common import iso, now
from api.matcher.live import MODELS
from api.matcher.optimizer import optimize
from api.matcher.pricing import prices
from api.matcher.workload import Workload


def test_catalog(client):
    rows = client.get("/chips").json()["chips"]
    chips = [c for c in rows if not c["needs_source"] and c["price_per_hour"] is not None]
    rates = {c["id"]: c["price_per_hour"] for c in chips}
    assert set(rates) == {"T4", "L4", "L40S", "A100", "A100-80", "H100", "H200", "B200"}
    assert all(c["source_url"] and c["compute_tflops"] > 0 and c["mem_bandwidth_gbps"] > 0 for c in chips)
    w = Workload(kind="chat", model_id="llama3.2:1b", bits=16, users_at_peak=1,
                 input_tokens=1000, output_tokens=250, context_tokens=4000,
                 first_token_s=2, ms_per_token=100, start=iso(now()), periods=2)
    plan = optimize(w, MODELS[w.model_id], chips, dict.fromkeys(rates, 1))
    assert plan == {"T4": 1}
    quote = prices(plan, rates, w.periods)
    assert quote["per_hour"] == 0.55 and quote["per_month"] == 396
    print("Catalog:", len(chips), "priced choices.", plan, quote)


def test_catalog_upgrade(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "DATABASE_PATH", str(tmp_path / "upgrade.db"))
    db.init()
    with db.transaction() as con:
        con.execute("UPDATE chips SET date_read=NULL, compute_tflops=NULL WHERE id IN ('T4','L4')")
        con.execute("UPDATE chips SET added_by_user=1 WHERE id='L4'")
    db.init()
    with db.transaction() as con:
        assert con.execute("SELECT compute_tflops FROM chips WHERE id='T4'").fetchone()[0] == 65
        assert con.execute("SELECT compute_tflops FROM chips WHERE id='L4'").fetchone()[0] is None
