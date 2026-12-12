"""Reads published GPU prices and specs from the pages listed under "read" in data/string_sources.json.

Nothing else is read. Every row carries the page it came from and the time it was read. A number that does
not appear in the text that was read is dropped (see `in_text`).
"""
import json
import os
import re
from pathlib import Path

import httpx

SOURCES = Path(__file__).resolve().parent.parent.parent / "data" / "string_sources.json"
GPUS = ["T4", "L4", "L40S", "RTX PRO 6000", "A100", "H100", "H200", "B200"]
SPEC_FIELDS = ("memory_gb", "mem_bandwidth_gbps", "compute_tflops")


class ReadFailed(Exception):
    pass


def sources() -> dict:
    return json.loads(SOURCES.read_text(encoding="utf-8"))


def allowed(url: str) -> bool:
    """Only an address listed under "read" may be read by a program."""
    return any(url.startswith(s["url"]) for s in sources()["read"])


def in_text(value: float, text: str) -> bool:
    """True when the number is written in the page text, as read. 2.5 matches "2.5", "2.50" or "2.500";
    a whole number also matches with a thousands comma ("1,979")."""
    if value is None:
        return False
    found = set()
    for m in re.finditer(r"\d[\d,]*(?:\.\d+)?", text):
        s = m.group(0).replace(",", "")
        try:
            found.add(round(float(s), 6))
        except ValueError:
            pass
    return round(float(value), 6) in found


def _get(url: str, params: dict | None, get) -> httpx.Response:
    if not allowed(url):
        raise ReadFailed(f"{url} is not on the list of pages we may read.")
    try:
        r = get(url, params=params, timeout=20)
    except httpx.HTTPError as e:
        raise ReadFailed(f"Could not reach {url}: {e.__class__.__name__}") from e
    if r.status_code != 200:
        raise ReadFailed(f"{url} answered {r.status_code}.")
    return r


def azure(read_at: str, get=httpx.get) -> list[dict]:
    """Per-GPU hourly Linux pay-as-you-go price for each listed Azure machine size, in US dollars.
    A size with several GPUs is divided by its GPU count. Raises ReadFailed if nothing could be read."""
    src = next(s for s in sources()["read"] if s["provider"] == "Microsoft Azure")
    rows, errors = [], []
    for sku in src["skus"]:
        flt = src["filter"].replace("<region>", sku["region"]).replace("<sku>", sku["sku"])
        url, params, items, text = src["url"], {"$filter": flt, "currencyCode": "USD"}, [], ""
        try:
            for _ in range(5):  # the feed pages; one size is a handful of rows
                r = _get(url, params, get)
                text += r.text
                body = r.json()
                items += body.get("Items", [])
                url, params = body.get("NextPageLink"), None
                if not url:
                    break
        except (ReadFailed, ValueError) as e:
            errors.append(f"{sku['gpu']}: {e}")
            continue
        good = [i for i in items
                if "Windows" not in (i.get("productName") or "")
                and not re.search(r"\b(Spot|Low)\b", i.get("skuName") or "")
                and (i.get("unitOfMeasure") or "") == "1 Hour"
                and (i.get("type") or "Consumption") == "Consumption"
                and (i.get("currencyCode") or "USD") == "USD"
                and isinstance(i.get("retailPrice"), (int, float)) and i["retailPrice"] > 0
                and in_text(i["retailPrice"], text)]
        if not good:
            errors.append(f"{sku['gpu']}: no Linux pay-as-you-go price in the feed for {sku['sku']}")
            continue
        price = min(i["retailPrice"] for i in good)
        n = sku.get("divide_by") or sku.get("gpus") or 1
        note = f"Azure {sku['sku']} in {sku['region']}, Linux, pay as you go"
        if n > 1:
            note += f"; ${price} for {n} GPUs, divided by {n}"
        if sku.get("differs"):
            note += f". {sku['differs']}"
        rows.append({"gpu": sku["gpu"], "provider": "Microsoft Azure", "price_per_hour": round(price / n, 4),
                     "source_url": src["source_url"], "read_at": read_at, "note": note})
    if not rows:
        raise ReadFailed("; ".join(errors) or "nothing read")
    return rows


# ---- Specs through String ------------------------------------------------------------------------------------

def string_key() -> str:
    return os.environ.get("STRING_API_KEY", "")


def wikipedia_specs(read_at: str, read_page=None) -> list[dict]:
    """Memory, memory speed and FP16 compute from Wikipedia's data center GPU table.

    `read_page(url)` returns (text, rows): the page text as read, and a list of
    {gpu, memory_gb, mem_bandwidth_gbps, compute_tflops} pulled from it. It is String in the product and a stand-in in
    tests. Every value is checked against the text; one that is not written there is left blank."""
    src = next(s for s in sources()["read"] if s["provider"] == "Wikipedia")
    if read_page is None:
        from .string_reader import read_specs  # needs STRING_API_KEY
        read_page = read_specs
    if not allowed(src["url"]):
        raise ReadFailed("Wikipedia is not on the list.")
    text, found = read_page(src["url"])
    rows = []
    for f in found:
        gpu = f.get("gpu")
        if gpu not in GPUS:
            continue
        for field in SPEC_FIELDS:
            v = f.get(field)
            if isinstance(v, (int, float)) and not isinstance(v, bool) and v > 0 and in_text(v, text):
                rows.append({"gpu": gpu, "field": field, "value": float(v), "source_url": src["url"],
                             "read_at": read_at})
    if not rows:
        raise ReadFailed("No spec from the page could be found written in its text.")
    return rows
