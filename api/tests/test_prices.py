"""Prices and specs. The Azure feed and String are stand-ins here; these numbers exist only in tests."""
import json

import httpx
import pytest

from api import db
from api.prices import feeds, routes
from api.tests.conftest import DESK


class Resp:
    def __init__(self, body, status=200):
        self.status_code, self.text = status, json.dumps(body)
        self._body = body

    def json(self):
        return self._body


def item(sku, price, product="Virtual Machines NC Series", sku_name="NC4as T4 v3"):
    return {"armSkuName": sku, "retailPrice": price, "unitPrice": price, "currencyCode": "USD",
            "unitOfMeasure": "1 Hour", "type": "Consumption", "productName": product, "skuName": sku_name}


def fake_get(prices):
    """prices: sku -> list of items; a missing sku answers 500."""
    def get(url, params=None, timeout=None):
        assert url.startswith("https://prices.azure.com/")
        sku = params["$filter"].split("armSkuName eq '")[1].split("'")[0]
        if sku not in prices:
            return Resp({}, 500)
        return Resp({"Items": prices[sku], "NextPageLink": None})
    return get


def test_azure_divides_eight_gpu_rows_and_skips_windows_and_spot():
    get = fake_get({
        "Standard_NC4as_T4_v3": [item("Standard_NC4as_T4_v3", 0.526),
                                 item("Standard_NC4as_T4_v3", 0.71, product="Virtual Machines NC Series Windows"),
                                 item("Standard_NC4as_T4_v3", 0.1, sku_name="NC4as T4 v3 Spot")],
        "Standard_ND96isr_H200_v5": [item("Standard_ND96isr_H200_v5", 84.8, sku_name="ND96isr H200 v5")],
    })
    rows = {r["gpu"]: r for r in feeds.azure("2026-12-12T20:00:00Z", get=get)}
    assert rows["T4"]["price_per_hour"] == 0.526
    assert rows["H200"]["price_per_hour"] == 10.6
    assert "divided by 8" in rows["H200"]["note"]
    assert set(rows) == {"T4", "H200"}  # A100 and H100 answered 500 and are left out
    assert all(r["source_url"].startswith("https://azure.microsoft.com/") and r["read_at"] for r in rows.values())


def test_number_must_be_in_the_text():
    assert feeds.in_text(2.5, "costs $2.50 an hour")
    assert feeds.in_text(1979, "1,979 TFLOPS")
    assert not feeds.in_text(80, "80.5 GB")
    assert not feeds.in_text(3.35, "3.3 TB/s")


def test_spec_not_in_page_text_is_dropped():
    page = "H100 SXM 80 GB HBM3 3352 GB/s FP16 989.4 TFLOPS. T4 16 GB"
    found = [{"gpu": "H100", "memory_gb": 80, "mem_bandwidth_gbps": 3352, "compute_tflops": 1979},  # 1979 invented
             {"gpu": "T4", "memory_gb": 16},
             {"gpu": "Made Up", "memory_gb": 16}]
    rows = feeds.wikipedia_specs("2026-12-12T20:00:00Z", read_page=lambda url: (page, found))
    got = {(r["gpu"], r["field"]): r["value"] for r in rows}
    assert got == {("H100", "memory_gb"): 80, ("H100", "mem_bandwidth_gbps"): 3352, ("T4", "memory_gb"): 16}
    assert all("wikipedia.org" in r["source_url"] for r in rows)


def test_only_listed_pages_can_be_read():
    assert feeds.allowed("https://prices.azure.com/api/retail/prices")
    for bad in ("https://lightning.ai/pricing", "https://www.runpod.io/pricing", "https://www.nvidia.com/x"):
        assert not feeds.allowed(bad)
        with pytest.raises(feeds.ReadFailed):
            feeds._get(bad, None, get=lambda *a, **k: Resp({}))


@pytest.fixture
def clean(client, monkeypatch):
    con = db.connect()
    for t in ("prices", "specs", "source_reads"):
        con.execute(f"DELETE FROM {t}")
    con.close()
    return client


def test_get_prices_starts_empty(clean):
    r = clean.get("/prices").json()
    assert r["prices"] == [] and r["specs"] == [] and r["last_read"] == {}
    assert "Refresh" in r["empty"]


def test_refresh_needs_the_desk(clean):
    assert clean.post("/prices/refresh").status_code == 401


def test_failed_read_keeps_last_good_number_and_date(clean, monkeypatch):
    good = fake_get({"Standard_NC4as_T4_v3": [item("Standard_NC4as_T4_v3", 0.526)]})
    monkeypatch.setitem(routes.READERS, "azure", (lambda at: feeds.azure(at, get=good), "prices"))
    monkeypatch.setitem(routes.READERS, "wikipedia", (lambda at: (_ for _ in ()).throw(feeds.ReadFailed("no key")), "specs"))
    first = clean.post("/prices/refresh", headers=DESK).json()
    assert first["refresh"]["azure"]["ok"] and not first["refresh"]["wikipedia"]["ok"]
    t4 = first["prices"][0]
    assert (t4["gpu"], t4["price_per_hour"]) == ("T4", 0.526)
    good_at = first["last_read"]["azure"]["last_good"]

    def down(url, params=None, timeout=None):
        raise httpx.ConnectError("down")
    monkeypatch.setitem(routes.READERS, "azure", (lambda at: feeds.azure(at, get=down), "prices"))
    second = clean.post("/prices/refresh", headers=DESK).json()
    assert second["prices"] == first["prices"]  # same number, same read_at
    assert second["last_read"]["azure"]["last_good"] == good_at
    assert "Could not reach" in second["last_read"]["azure"]["error"]
    assert second["last_read"]["wikipedia"]["last_good"] is None


class Posted:
    def __init__(self, replies):
        self.replies, self.calls = list(replies), []

    def __call__(self, url, json=None, headers=None, timeout=None):
        self.calls.append((url, json, headers))
        return self.replies.pop(0)


WIKI = "https://en.wikipedia.org/wiki/List_of_Nvidia_graphics_processing_units"


def test_string_reads_an_allowed_page_with_an_optional_key(monkeypatch):
    from api.prices import string_reader
    monkeypatch.delenv("STRING_API_KEY", raising=False)
    post = Posted([Resp({"markdown": "# Nvidia GPUs"})])
    assert string_reader.read_page(WIKI, post=post) == "# Nvidia GPUs"
    url, body, headers = post.calls[0]
    assert url == "https://request.usestring.ai/v1/fetch" and body == {"url": WIKI, "format": "markdown"}
    assert headers == {}
    monkeypatch.setenv("STRING_API_KEY", "test-only")
    post = Posted([Resp({"markdown": "x"})])
    string_reader.read_page(WIKI, post=post)
    assert post.calls[0][2] == {"Authorization": "Bearer test-only"}


def test_string_refuses_pages_not_on_the_list_and_reports_its_reason():
    from api.prices import string_reader
    with pytest.raises(feeds.ReadFailed, match="not on the list"):
        string_reader.read_page("https://lightning.ai/pricing", post=Posted([]))
    with pytest.raises(feeds.ReadFailed, match="403"):
        string_reader.read_page(WIKI, post=Posted([Resp({"error": "restricted"}, 403)]))


def test_string_specs_are_checked_against_the_plain_page_text():
    from api.prices import string_reader
    page = "| H100 | 80 GB | 3352 GB/s | FP16 989.4 |"
    post = Posted([Resp({"markdown": page}),
                   Resp({"json": {"gpus": [{"gpu": "H100", "memory_gb": 80, "mem_bandwidth_gbps": 3352,
                                            "compute_tflops": 1979}]}})])
    rows = feeds.wikipedia_specs("2026-12-12T20:00:00Z", read_page=lambda u: string_reader.read_specs(u, post=post))
    assert {(r["field"], r["value"]) for r in rows} == {("memory_gb", 80), ("mem_bandwidth_gbps", 3352)}
    assert "jsonSchema" in post.calls[1][1]
