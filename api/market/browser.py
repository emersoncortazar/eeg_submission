"""SS7: open Azure's public price page in String's cloud browser, find one GPU's machine size, and bring back
its price with a screenshot as proof.

Needs a real STRING_API_KEY (String Browser refuses without one: key_unknown) and `pip install playwright`
(no browser download: the browser runs at String). Each session is billed by time, so it is capped at 2 minutes.
Only Azure's page from the "read" list in data/string_sources.json is opened.

Not yet run live: the machine this was written on cannot reach String. Tested with a stand-in browser only.

    python -m api.market.browser H100        # prints the price and saves screens/H100-<time>.png
"""
import base64
import re
import sys
from pathlib import Path

from .. import settings
from ..common import iso, now
from . import reader

CONNECT = "wss://browser.usestring.ai/v1/connect?timeout=2m"
PRICE = re.compile(r"\$\s?(\d[\d,]*\.\d+)\s*/\s*(?:hour|hr)", re.I)


class LookFailed(Exception):
    pass


def azure_source() -> dict:
    return next(s for s in reader.sources()["read"] if s["provider"] == "Microsoft Azure")


def size_name(sku: str) -> str:
    """Standard_NC40ads_H100_v5 -> 'NC40ads H100 v5', the way the price page writes it."""
    return sku.removeprefix("Standard_").replace("_", " ")


def look(gpu: str, connect=None) -> dict:
    src = azure_source()
    sku = next((s for s in src["skus"] if s["gpu"] == gpu), None)
    if not sku:
        raise LookFailed(f"Azure's list in data/string_sources.json has no machine size for {gpu}.")
    if not settings.STRING_API_KEY:
        raise LookFailed("String's browser needs STRING_API_KEY in .env.")
    url = src["source_url"]
    if connect is None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as e:
            raise LookFailed("Install Playwright first: pip install playwright") from e

        def connect(fn):
            with sync_playwright() as p:
                b = p.chromium.connect_over_cdp(CONNECT, headers={"Authorization": f"Bearer {settings.STRING_API_KEY}"})
                try:
                    return fn(b)
                finally:
                    b.close()

    name = size_name(sku["sku"])

    def run(browser):
        page = browser.contexts[0].pages[0]
        page.goto(url, timeout=60000)
        cell = page.get_by_text(name, exact=True).first
        try:
            cell.wait_for(timeout=30000)
        except Exception as e:
            raise LookFailed(f"{name} was not found on the page.") from e
        row = cell.locator("xpath=ancestor::tr[1]")
        text = row.inner_text()
        shot = row.screenshot()
        return text, shot

    try:
        text, shot = connect(run)
    except LookFailed:
        raise
    except Exception as e:
        raise LookFailed(f"String's browser failed: {e.__class__.__name__}: {str(e)[:200]}") from e
    m = PRICE.search(text)
    if not m:
        raise LookFailed(f"The {name} row has no price per hour: {text[:120]!r}")
    total = float(m.group(1).replace(",", ""))
    n = sku.get("gpus") or 1
    return {"gpu": gpu, "provider": "Microsoft Azure", "size": name,
            "price_per_hour": round(total / n, 4), "row_text": " ".join(text.split()),
            "note": (f"${total}/hour for {n} GPUs, divided by {n}. " if n > 1 else "")
                    + "Region and currency are whatever the page showed by default; the feed price is for "
                    + sku["region"] + ".",
            "source_url": url, "read_at": iso(now()), "screenshot_png": base64.b64encode(shot).decode()}


if __name__ == "__main__":
    got = look(sys.argv[1] if len(sys.argv) > 1 else "H100")
    out = Path("screens")
    out.mkdir(exist_ok=True)
    f = out / f"{got['gpu']}-{got['read_at'].replace(':', '')}.png"
    f.write_bytes(base64.b64decode(got.pop("screenshot_png")))
    print(got, f"\nScreenshot: {f}")
