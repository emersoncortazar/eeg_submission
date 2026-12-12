"""Reads allowed pages through String (docs.usestring.ai).

POST https://request.usestring.ai/v1/fetch with {"url": ..., "format": "markdown"} returns the page as Markdown.
A key is optional (there is a daily allowance without one); with STRING_API_KEY in .env it is sent as a Bearer token.
Adding "jsonSchema" asks String to pull structured rows out of the page; every value it returns is still checked
against the page text before it is kept (feeds.in_text).

Not yet run against the real service from the machine this was written on (its network blocks String).
Try it by hand:  python -m api.prices.string_reader https://en.wikipedia.org/wiki/List_of_Nvidia_graphics_processing_units
"""
import sys

import httpx

from . import feeds

FETCH = "https://request.usestring.ai/v1/fetch"

SPEC_SCHEMA = {
    "type": "object",
    "properties": {"gpus": {"type": "array", "items": {"type": "object", "properties": {
        "gpu": {"type": "string", "enum": feeds.GPUS,
                "description": "Which of these data center GPUs the table row is. Skip rows that are none of them."},
        "memory_gb": {"type": ["number", "null"], "description": "Memory size in GB, as written in the table"},
        "mem_bandwidth_gbps": {"type": ["number", "null"], "description": "Memory bandwidth in GB/s, as written"},
        "compute_tflops": {"type": ["number", "null"],
                           "description": "FP16 (half precision) dense TFLOPS as written. Null if the table gives no FP16 figure for that row. Never another precision."},
    }, "required": ["gpu"]}}},
    "required": ["gpus"],
}


def _headers() -> dict:
    key = feeds.string_key()
    return {"Authorization": f"Bearer {key}"} if key else {}


def _text_of(body) -> str:
    if isinstance(body, str):
        return body
    for k in ("markdown", "content", "text"):
        if isinstance(body.get(k), str):
            return body[k]
    if isinstance(body.get("data"), dict):
        return _text_of(body["data"])
    return ""


def _rows_of(body) -> list:
    for k in ("json", "extracted", "result", "data", "object"):
        v = body.get(k) if isinstance(body, dict) else None
        if isinstance(v, dict):
            if isinstance(v.get("gpus"), list):
                return v["gpus"]
            inner = _rows_of(v)
            if inner:
                return inner
    return body.get("gpus", []) if isinstance(body, dict) else []


def fetch(url: str, json_schema: dict | None = None, post=httpx.post) -> dict:
    """One String fetch of an allowed page. Raises ReadFailed with String's reason on a refusal."""
    if not feeds.allowed(url):
        raise feeds.ReadFailed(f"{url} is not on the list of pages we may read.")
    payload = {"url": url, "format": "markdown"}
    if json_schema:
        payload["jsonSchema"] = json_schema
    try:
        r = post(FETCH, json=payload, headers=_headers(), timeout=60)
    except httpx.HTTPError as e:
        raise feeds.ReadFailed(f"Could not reach String: {e.__class__.__name__}") from e
    if r.status_code != 200:
        raise feeds.ReadFailed(f"String answered {r.status_code}: {r.text[:200]}")
    try:
        return r.json()
    except ValueError:
        return {"markdown": r.text}


def read_page(url: str, post=httpx.post) -> str:
    """SS1: the page as Markdown."""
    text = _text_of(fetch(url, post=post))
    if not text:
        raise feeds.ReadFailed("String returned no page text.")
    return text


def read_specs(url: str, post=httpx.post):
    """SS3: (page text, rows). The text comes from a plain fetch so the check does not trust the extraction."""
    text = read_page(url, post=post)
    rows = _rows_of(fetch(url, json_schema=SPEC_SCHEMA, post=post))
    return text, rows


if __name__ == "__main__":
    page = read_page(sys.argv[1] if len(sys.argv) > 1 else feeds.sources()["read"][-1]["url"])
    print(f"{len(page)} characters read. Start:\n{page[:500]}")
