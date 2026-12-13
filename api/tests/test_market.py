"""Reading GPU prices and specs. The page and prices below are test inputs; nothing here appears in the product."""
import time
from threading import Event

import pytest

from api import settings
from api.market import reader
from api.tests.conftest import DESK
from api.tests.test_lightning import ask

HEAD = "<tr><th rowspan=2>Model</th><th colspan=2>Memory</th><th>Power</th></tr><tr><th>Size (GB)</th><th>Bandwidth (GB/s)</th><th>Half precision Tensor Core FP16</th></tr>"


def wiki(*rows):
    body = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f"<table><tr><td>T4 GPU menu</td></tr></table><table>{HEAD}{body}</table>"


PAGE = wiki(("T4 GPU accelerator<sup>[1]</sup>", "16", "320<sup>[2]</sup>", "64.8"), ("L4 GPU accelerator", "24", "300", "121.0"),
            ("A100 GPU accelerator (PCIe card)", "40 or 80", "1,555", "312.0"), ("B200 GPU accelerator", "180", "8000", "1191.2"),
            ("L40S GPU accelerator", "48", "Unknown", "9999999"))


@pytest.fixture
def web(monkeypatch):
    asked = []

    def http(url, body=None, headers=None):
        asked.append((url, body, headers))
        if url == reader.STRING:
            return {"statusCode": 200, "data": PAGE}
        n = 80.0 if "H200" in url else 2.0
        item = {"currencyCode": "USD", "unitOfMeasure": "1 Hour", "productName": "VM", "skuName": "x"}
        return {"Items": [{**item, "retailPrice": n}, {**item, "retailPrice": 9.0, "productName": "VM Windows"}, {**item, "retailPrice": 0.1, "skuName": "x Spot"}]}
    monkeypatch.setattr(reader, "http", http)
    monkeypatch.setattr(settings, "PRICES_EVERY_S", 0)
    return asked


def test_only_clear_single_values_are_kept(client, web):
    got = client.post("/prices/refresh", headers=DESK).json()
    specs = {(s["gpu"], s["field"]): s["value"] for s in got["specs"]}
    assert specs[("T4", "mem_bandwidth_gbps")] == 320 and specs[("A100", "mem_bandwidth_gbps")] == 1555
    assert ("A100", "memory_gb") not in specs                  # "40 or 80" is not one value
    assert ("L40S", "mem_bandwidth_gbps") not in specs and ("L40S", "compute_tflops") not in specs     # a word, and an impossible value
    assert ("B200", "memory_gb") in specs and ("B200", "compute_tflops") not in specs                  # marked to skip in the sources file
    prices = {p["gpu"]: p["price_per_hour"] for p in got["prices"]}
    assert prices["T4"] == 2.0 and prices["H200"] == 10.0      # never Windows or Spot; an 8-GPU server is divided by 8
    assert got["problems"] == [] and client.get("/prices").json()["last_read"]


def test_it_never_asks_to_get_past_a_captcha_and_reads_only_allowed_sites(client, web):
    client.post("/prices/refresh", headers=DESK)
    pages = [b for u, b, _ in web if u == reader.STRING]
    assert pages and all(p["solveCaptcha"] is False for p in pages)
    touched = " ".join([p["url"] for p in pages] + [u for u, _, _ in web])
    assert not any(x in touched for x in ("lightning.ai", "runpod", "coreweave", "nvidia.com"))


def test_a_source_that_fails_keeps_its_last_numbers(client, web, monkeypatch):
    before = client.post("/prices/refresh", headers=DESK).json()

    def broken(url):
        raise reader.Unreadable("it could not be reached")
    monkeypatch.setattr(reader, "page", broken)
    after = client.post("/prices/refresh", headers=DESK).json()
    assert after["specs"] == before["specs"] and "Wikipedia was not read" in after["problems"][0]
    monkeypatch.setattr(reader, "page", lambda url: "<table><tr><td>moved</td></tr></table>")
    assert "its table has changed" in client.post("/prices/refresh", headers=DESK).json()["problems"][0]


def test_first_failed_spec_check_still_has_dated_catalog_and_studio_rates(client, web, monkeypatch):
    monkeypatch.setattr(reader, "page", lambda _: "")
    result = client.post("/prices/refresh", headers=DESK).json()
    assert not result["specs"] and "Wikipedia was not read" in result["problems"][0]
    chips = {c["id"]: c for c in client.get("/chips").json()["chips"]}
    l4, studio = chips["L4"], chips["A100-80"]
    assert l4["date_read"] and "nvidia.com" in l4["source_url"]
    assert l4["price_source_url"] == "https://lightning.ai/pricing" and l4["price_per_hour"] == 0.79
    assert studio["price_source_url"] is None and "Studio" in studio["price_note"]
    assert studio["memory_gb"] == 80 and chips["A100"]["memory_gb"] == 40
    best = ask(client, "qwen2.5-14b", 20).json()["options"][0]
    assert best["per_hour"] == studio["price_per_hour"] == 2.71
    assert studio["price_note"] in best["working"]


def test_anyone_may_look_but_only_the_desk_may_refresh_and_not_too_often(client, web, monkeypatch):
    assert client.get("/prices").json() == {"prices": [], "specs": [], "last_read": None}
    assert client.post("/prices/refresh").status_code == 401
    monkeypatch.setattr(settings, "PRICES_EVERY_S", 60)
    assert client.post("/prices/refresh", headers=DESK).status_code == 200
    assert client.post("/prices/refresh", headers=DESK).json()["code"] == "too_soon"


@pytest.mark.parametrize("fails", [False, True])
def test_slow_refresh_serves_saved_rows_and_only_starts_once(client, web, monkeypatch, fails):
    before = client.post("/prices/refresh", headers=DESK).json()
    release, calls = Event(), []

    def slow_prices(source):
        calls.append(source["provider"])
        release.wait(5)
        if fails:
            raise reader.Unreadable("it could not be reached")
        return [{**p, "price_per_hour": p["price_per_hour"] + 1} for p in before["prices"]]

    monkeypatch.setattr(reader, "prices", slow_prices)
    try:
        for _ in range(2):
            start = time.perf_counter()
            response = client.post("/prices/refresh", headers=DESK)
            assert time.perf_counter() - start < 1
            assert response.status_code == 202 and response.json()["refreshing"]
            assert response.json()["prices"] == before["prices"]
        assert client.get("/prices").json()["refreshing"]
        assert client.post("/prices/refresh").status_code == 401
        assert calls == ["Microsoft Azure"]
    finally:
        release.set()

    deadline = time.monotonic() + 3
    while (done := client.get("/prices").json()).get("refreshing"):
        assert time.monotonic() < deadline
        time.sleep(0.01)
    if fails:
        assert done["prices"] == before["prices"]
        assert "Microsoft Azure was not read" in done["problems"][0]
    else:
        assert done["prices"][0]["price_per_hour"] == before["prices"][0]["price_per_hour"] + 1
        assert not done.get("problems")
    assert done["specs"]
    assert calls == ["Microsoft Azure"]
