"""Fill the blanks in data/chips.json from the specs the server has read (GET /prices, from Emerson's api/market).

Only a field that is empty (null) is filled. Nothing already there is changed. Each filled field gets its own
source link and read time under "sources", and is listed under "needs_eye_check" until a person compares it with
the maker's data sheet by hand and removes it from that list.

    python tools/fill_chips.py --server http://localhost:8000        # press "Check prices now" first
    python tools/fill_chips.py --server http://localhost:8000 --dry-run
"""
import argparse
import json
import sys
import urllib.request
from pathlib import Path

CHIPS = Path(__file__).resolve().parent.parent / "data" / "chips.json"
FIELDS = ("memory_gb", "mem_bandwidth_gbps", "compute_tflops")


def fill(chips: dict, specs: list[dict]) -> list[str]:
    """Changes chips in place. Returns one line for each value filled."""
    done = []
    by_id = {c["id"]: c for c in chips["chips"]}
    for s in specs:
        c = by_id.get(s.get("gpu"))
        if not c or s.get("field") not in FIELDS or not s.get("source_url") or not s.get("read_at"):
            continue
        if c.get(s["field"]) is not None:
            continue
        c[s["field"]] = s["value"]
        c.setdefault("sources", {})[s["field"]] = {"url": s["source_url"], "read_at": s["read_at"],
                                                   **({"note": s["note"]} if s.get("note") else {})}
        check = c.setdefault("needs_eye_check", [])
        if s["field"] not in check:
            check.append(s["field"])
        done.append(f"{c['id']} {s['field']} = {s['value']}  ({s['source_url']})")
    return done


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--server", default="http://localhost:8000")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    with urllib.request.urlopen(a.server.rstrip("/") + "/prices", timeout=20) as r:
        specs = json.load(r).get("specs", [])
    if not specs:
        print("The server has no specs yet. Press 'Check prices now' on the Lightning tab, then run this again.")
        return 1
    chips = json.loads(CHIPS.read_text(encoding="utf-8"))
    done = fill(chips, specs)
    print("\n".join(done) or "Nothing to fill: every blank either has no spec read for it or is already filled.")
    if done and not a.dry_run:
        CHIPS.write_text(json.dumps(chips, indent=2) + "\n", encoding="utf-8")
        print(f"\nWrote {CHIPS}. Each filled field is listed under needs_eye_check: compare it with the data sheet by hand.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
