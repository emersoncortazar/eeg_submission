"""Reads GPU prices and specs from public sources that allow it. Nothing is guessed.

Specs come from Wikipedia's table, read through String (usestring.ai). Prices come from Azure's own public price feed.
What may be read, and which row is which GPU, is in data/string_sources.json. A value is taken only from the one cell it
should be in; a cell that lists several values, or none, is left out, and so is anything the file says to skip.
"""
import json
import re
import urllib.error
import urllib.parse
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

from .. import settings

SOURCES = Path(__file__).resolve().parents[2] / "data" / "string_sources.json"
STRING = "https://request.usestring.ai/v1/fetch"
LIMITS = {"memory_gb": (4, 2000), "mem_bandwidth_gbps": (50, 100000), "compute_tflops": (1, 100000)}


class Unreadable(Exception):
    """A source that could not be read, with the reason in plain words."""


def sources() -> dict:
    return json.loads(SOURCES.read_text(encoding="utf-8"))


def http(url: str, body: dict | None = None, headers: dict | None = None) -> dict:
    req = urllib.request.Request(url, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "vitals/0.1", **(headers or {})})
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read())
    except urllib.error.HTTPError as e:
        raise Unreadable(f"it answered {e.code}") from None
    except (OSError, ValueError):
        raise Unreadable("it could not be reached") from None


def page(url: str) -> str:
    """One public page through String. It never asks String to get past a captcha."""
    key = {"Authorization": f"Bearer {settings.STRING_API_KEY}"} if settings.STRING_API_KEY else {}
    got = http(STRING, {"url": url, "solveCaptcha": False}, key)
    if got.get("statusCode") != 200 or not isinstance(got.get("data"), str):
        raise Unreadable(f"the page answered {got.get('statusCode')}")
    return got["data"]


class Tables(HTMLParser):
    """Every table on a page as plain rows. A cell that spans rows or columns is repeated in each place it covers."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tables, self._open, self._cell, self._skip = [], [], None, 0

    def handle_starttag(self, tag, attrs):
        if tag == "table":
            self._open.append([])
            self.tables.append(self._open[-1])
        elif tag == "tr" and self._open:
            self._open[-1].append([])
        elif tag in ("td", "th") and self._open and self._open[-1]:
            a = dict(attrs)
            span = [int(re.sub(r"\D", "", a.get(k) or "1") or 1) for k in ("rowspan", "colspan")]
            self._cell = ["", *span]
            self._open[-1][-1].append(self._cell)
        elif tag in ("sup", "style", "script"):      # footnote marks are not part of a value
            self._skip += 1
        elif tag == "br" and self._cell:
            self._cell[0] += " "

    def handle_endtag(self, tag):
        if tag == "table" and self._open:
            self._open.pop()
            self._cell = None
        elif tag in ("td", "th"):
            self._cell = None
        elif tag in ("sup", "style", "script") and self._skip:
            self._skip -= 1

    def handle_data(self, data):
        if self._cell and not self._skip:
            self._cell[0] += data


def rows(table: list) -> list[list[str]]:
    out, below = [], {}
    for i, cells in enumerate(table):
        row, cells = [], list(cells)
        while cells or (i, len(row)) in below:
            if (i, len(row)) in below:
                row.append(below[i, len(row)])
                continue
            text, down, across = cells.pop(0)
            text = re.sub(r"\s+", " ", text).strip()
            for _ in range(min(across, 60)):
                for k in range(1, min(down, 80)):
                    below[i + k, len(row)] = text
                row.append(text)
        out.append(row)
    return out


def number(text: str) -> float | None:
    """The value of a cell that holds exactly one number and nothing else."""
    m = re.fullmatch(r"(\d[\d,]*(?:\.\d+)?)", text.strip())
    return float(m.group(1).replace(",", "")) if m else None


def specs(html: str, source: dict) -> list[dict]:
    parser = Tables()
    parser.feed(html)
    want = source["columns"]
    for table in parser.tables:
        grid = rows(table)
        head = next((r for r in grid[:3] if all(any(c.startswith(w) for c in r) for w in want.values())), None)
        if head and any(r and r[0].startswith(source["gpus"][0]["row"]) for r in grid):
            break
    else:
        raise Unreadable("its table has changed")
    where = {field: next(i for i, c in enumerate(head) if c.startswith(w)) for field, w in want.items()}
    out = []
    for g in source["gpus"]:
        found = [r for r in grid if r and r[0].startswith(g["row"])]
        if len(found) != 1:          # missing, or two rows could be meant
            continue
        for field, i in where.items():
            v = number(found[0][i]) if i < len(found[0]) else None
            lo, hi = LIMITS[field]
            if v is None or not lo <= v <= hi or field in g.get("skip", {}):
                continue
            out.append({"gpu": g["gpu"], "field": field, "value": v, "note": g.get("note"), "source_url": source["url"] + source.get("anchor", "")})
    return out


def prices(source: dict) -> list[dict]:
    """One price for each GPU from Azure's feed. A server with several GPUs is divided by how many it has."""
    out = []
    for s in source["skus"]:
        q = f"armRegionName eq '{s['region']}' and armSkuName eq '{s['sku']}' and priceType eq 'Consumption'"
        items = http(source["url"] + "?$filter=" + urllib.parse.quote(q)).get("Items", [])
        found = {i["retailPrice"] for i in items if i.get("currencyCode") == "USD" and i.get("unitOfMeasure") == "1 Hour" and i.get("retailPrice")
                 and "Windows" not in i["productName"] and not re.search("Spot|Low", i["skuName"])}
        if len(found) == 1:          # none, or more than one price: not clear which, so left out
            out.append({"gpu": s["gpu"], "provider": source["provider"], "price_per_hour": round(found.pop() / s["gpus"], 4),
                        "note": s.get("note"), "source_url": source["source_url"]})
    return out
