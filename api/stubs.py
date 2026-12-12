"""Fixed responses, read from the same files the web app uses as fake data.

Every route starts here so nobody waits on anybody. Replace a stub with real
logic in your own routes file; delete the fake() call when you do.
"""
import json
from pathlib import Path

FAKE_DIR = Path(__file__).resolve().parent.parent / "web" / "src" / "fake"


def fake(name: str):
    return json.loads((FAKE_DIR / f"{name}.json").read_text(encoding="utf-8"))
