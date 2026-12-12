"""Looks through every file git tracks for things that must never be committed (P30).

    python tools/check_secrets.py        exits 1 and names the file and line if anything is found

It checks for files that hold secrets (.env, database files, keys) and for strings shaped like real keys or tokens.
The join code and the desk passcode are not shaped like anything, so they are caught by the .env rule: they live
only in .env, which git ignores.
"""
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BAD_FILES = re.compile(r"(^|/)(\.env(\.local)?|.*\.db|.*\.sqlite3?|.*\.pem|.*\.key|id_rsa.*)$")
BAD_TEXT = re.compile(
    r"sk-(ant-)?[A-Za-z0-9_-]{20,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16}"
    r"|xox[bpas]-[A-Za-z0-9-]{10,}|-----BEGIN [A-Z ]*PRIVATE KEY|AIza[0-9A-Za-z_-]{30,}"
    r"|(DESK_PASSCODE|JOIN_CODE|LLM_API_KEY|STRING_API_KEY)\s*=\s*(?!os\.|settings\.|[\"']{2}|\$|\.\*)[^\s#]{4,}")
ALLOWED = {"api/tests/conftest.py"}          # sets throwaway test values on purpose


def tracked() -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    return [f for f in out.splitlines() if f]


def problems(files: list[str]) -> list[str]:
    found = []
    for f in files:
        if BAD_FILES.search(f) and not f.endswith(".example"):
            found.append(f"{f}: this kind of file must not be committed")
            continue
        if f in ALLOWED or f.endswith((".png", ".jpg", ".ico", ".xlsx", ".pdf", ".lock", "package-lock.json")):
            continue
        try:
            text = (ROOT / f).read_text(encoding="utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        for n, line in enumerate(text.splitlines(), 1):
            if BAD_TEXT.search(line) and "check_secrets" not in f:
                found.append(f"{f}:{n}: looks like a key, token or passcode")
    return found


if __name__ == "__main__":
    bad = problems(tracked())
    print("\n".join(bad) or "Nothing that looks like a secret is tracked.")
    sys.exit(1 if bad else 0)
