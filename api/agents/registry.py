"""Machines that joined through the agent: who is up, who is down."""
import json
from datetime import timedelta

from .. import settings
from ..common import iso, now


def is_up(m: dict) -> bool:
    """Up means not marked down and, for an agent machine, heard from in the last 20 seconds."""
    if m["status"] != "up":
        return False
    if not m["agent_token"]:
        return True
    return bool(m["last_seen"]) and m["last_seen"] >= iso(now() - timedelta(seconds=settings.HEARTBEAT_TIMEOUT_S))


def view(m: dict, measurements: int = 0) -> dict:
    up = is_up(m)
    return {"id": m["id"], "chip_id": m["chip_id"], "name": m["reported_name"], "chip": m["reported_chip"],
            "os": m["reported_os"], "memory_gb": m["memory_gb"], "has_nvidia": bool(m["has_nvidia"]),
            "models_available": json.loads(m["models_available"] or "[]"), "up": up, "last_seen": m["last_seen"],
            "running": m["agent_status"] if up else None, "tokens_per_s": m["tokens_per_s"] if up else None,
            "via": m["via"] or "agent", "measurements": measurements, "operator_price_per_hour": m["operator_price_per_hour"]}
