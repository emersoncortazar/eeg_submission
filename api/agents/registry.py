"""Machines that joined through the agent: who is up, who is down."""
import json
import math
from datetime import timedelta

from .. import settings
from ..common import iso, now


SPECS = {"processor": str, "graphics": str, "cores": int, "memory_about_gb": (int, float)}
LIVE = {"processor_pct": 100, "memory_pct": 100, "gpu_pct": 100, "gpu_memory_pct": 100, "gpu_temp_c": 200,
        "steps_per_s": 1e9, "seconds_done": 1e5, "seconds_total": 1e5, "error": 1e6}     # name: the most it can be


def clean_specs(got) -> str:
    """Keeps only the facts the server knows, in the right type. A missing one stays missing."""
    got = got if isinstance(got, dict) else {}
    out = {k: (got[k].strip()[:120] if t is str else got[k]) for k, t in SPECS.items()
           if isinstance(got.get(k), t) and not isinstance(got[k], bool) and got[k] and (t is str or 0 < got[k] <= 10000)}
    return json.dumps(out)


def clean_live(got) -> str:
    got = got if isinstance(got, dict) else {}
    out = {k: got[k] for k, most in LIVE.items() if isinstance(got.get(k), (int, float)) and not isinstance(got[k], bool)
           and math.isfinite(got[k]) and 0 <= got[k] <= most}
    if isinstance(got.get("model"), str):
        out["model"] = got["model"][:60]
    if got.get("runs_on") in ("gpu", "processor"):
        out["runs_on"] = got["runs_on"]
    return json.dumps(out)


def is_up(m: dict) -> bool:
    """Up means not marked down and, for an agent machine, heard from in the last 20 seconds."""
    if m["status"] != "up":
        return False
    if not m["agent_token"]:
        return True
    return bool(m["last_seen"]) and m["last_seen"] >= iso(now() - timedelta(seconds=settings.HEARTBEAT_TIMEOUT_S))


def view(m: dict, measurements: int = 0) -> dict:
    up = is_up(m)
    out = {"id": m["id"], "chip_id": m["chip_id"], "name": m["reported_name"], "chip": m["reported_chip"],
            "os": m["reported_os"], "memory_gb": m["memory_gb"], "has_nvidia": bool(m["has_nvidia"]),
            "models_available": json.loads(m["models_available"] or "[]"), "up": up, "last_seen": m["last_seen"],
            "running": m["agent_status"] if up else None, "tokens_per_s": m["tokens_per_s"] if up else None,
            "specs": json.loads(m["specs"] or "{}"), "live": json.loads(m["live"] or "{}") if up else {},
            "via": m["via"] or "agent", "measurements": measurements, "operator_price_per_hour": m["operator_price_per_hour"]}
    if m.get("source") in ("import", "event"):     # from the operator's spreadsheet: no agent, so nothing it could report
        out.update(name=f"{m['chip_id']} at {m.get('site_name') or 'a site'} (machine {m['id']})", chip=m["chip_id"],
                   gpus=m["gpus"], via="import", running=None, available_from=m["available_from"])
    return out
