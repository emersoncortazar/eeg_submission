#!/usr/bin/env python3
"""The Vitals agent. Run it on a machine to add that machine to the fleet.

    python tools/agent.py --server http://localhost:8000 --name "Tin's laptop"

What it does: finds this machine's chip and memory, registers with the server,
sends a heartbeat every 5 seconds and asks for jobs. Ctrl-C leaves cleanly.

Safety rules, not optional:
  - It only ever calls out to the server. It opens no ports.
  - It will only ever serve a model named in MODELS below. It never runs a
    command, a script or a download address that the server sends.

Needs only Python 3.9 or later. No packages to install.
Not built yet: the self-test (E54) and running jobs (E55).
"""
import argparse
import json
import os
import platform
import subprocess
import sys
import time
import urllib.error
import urllib.request

# The only models this agent is willing to serve. A starting list for the team to confirm (task T45).
MODELS = ["llama3.2:1b", "llama3.2:3b", "qwen2.5:0.5b", "qwen2.5:1.5b", "gemma2:2b", "phi3:mini"]
OLLAMA = "http://localhost:11434"     # local only: the serving software on this same machine
BEAT_SECONDS = 5


def run(cmd):
    """Output of a fixed local command, or None. Never used for anything the server sends."""
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return out.stdout.strip() if out.returncode == 0 and out.stdout.strip() else None
    except (OSError, subprocess.SubprocessError):
        return None


def memory_gb():
    """Total system memory in GB (10^9 bytes), or None if it cannot be found."""
    try:
        system = platform.system()
        if system == "Windows":
            import ctypes

            class Status(ctypes.Structure):
                _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("total", "avail", "total_page", "avail_page",
                                                      "total_virtual", "avail_virtual", "avail_extended")]
            s = Status()
            s.length = ctypes.sizeof(Status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)):
                return round(s.total / 1e9, 1)
        elif system == "Darwin":
            out = run(["sysctl", "-n", "hw.memsize"])
            if out:
                return round(int(out) / 1e9, 1)
        else:
            with open("/proc/meminfo") as f:
                for line in f:
                    if line.startswith("MemTotal:"):
                        return round(int(line.split()[1]) * 1024 / 1e9, 1)
    except (OSError, ValueError, AttributeError):
        pass
    return None


def processor():
    system = platform.system()
    if system == "Darwin":
        return run(["sysctl", "-n", "machdep.cpu.brand_string"])
    if system == "Windows":
        try:
            import winreg
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DESCRIPTION\System\CentralProcessor\0") as k:
                return winreg.QueryValueEx(k, "ProcessorNameString")[0].strip()
        except OSError:
            pass
    if system == "Linux":
        try:
            with open("/proc/cpuinfo") as f:
                for line in f:
                    if line.startswith("model name"):
                        return line.split(":", 1)[1].strip()
        except OSError:
            pass
    return platform.processor() or None


def detect():
    """Reports exactly what was found. Anything not found is reported as unknown, never guessed."""
    found = {"os": f"{platform.system()} {platform.release()}".strip() or "unknown",
             "chip": processor() or "unknown", "memory_gb": memory_gb(), "has_nvidia": False}
    gpu = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    if gpu:
        try:
            name, mib = [x.strip() for x in gpu.splitlines()[0].split(",")]
            found.update(chip=name, memory_gb=round(int(mib) * 1.048576 / 1000, 1), has_nvidia=True)   # MiB to GB
        except ValueError:
            pass      # keep the processor and system memory; do not guess the GPU
    return found


def models_downloaded():
    """Models on the fixed list that the local serving software already has. Empty if it is not running."""
    try:
        with urllib.request.urlopen(OLLAMA + "/api/tags", timeout=3) as r:
            have = {m.get("name") for m in json.load(r).get("models", [])}
    except (OSError, ValueError):
        return []
    return [m for m in MODELS if m in have]


class Server:
    def __init__(self, address):
        self.address, self.token = address.rstrip("/"), None

    def call(self, method, path, body=None):
        req = urllib.request.Request(self.address + path, method=method,
                                     data=None if body is None else json.dumps(body).encode())
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("X-Agent-Token", self.token)
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.load(r)


def main():
    ap = argparse.ArgumentParser(description="Add this machine to the Vitals fleet.")
    ap.add_argument("--server", required=True, help="the server's address, for example http://localhost:8000")
    ap.add_argument("--name", required=True, help="what to call this machine, for example \"Tin's laptop\"")
    ap.add_argument("--once", action="store_true", help="register, send one heartbeat, and leave (for checking)")
    args = ap.parse_args()

    machine = {"name": args.name, **detect(), "models_available": models_downloaded()}
    mem = "unknown" if machine["memory_gb"] is None else f"{machine['memory_gb']} GB"
    print(f"This machine: {machine['chip']}, {mem} memory, {machine['os']}")
    print("Models ready to serve:", ", ".join(machine["models_available"]) or "none found")

    server = Server(args.server)

    def register():
        got = server.call("POST", "/agents/register", machine)
        server.token = got["agent_token"]
        print(f"Registered as machine {got['machine_id']}. Sending a heartbeat every {BEAT_SECONDS} seconds. Ctrl-C to leave.")

    status = "idle"
    try:
        while True:
            try:
                if not server.token:
                    register()
                server.call("POST", "/agents/heartbeat", {"status": status, "job_id": None, "tokens_per_s": None})
                job = server.call("GET", "/agents/jobs/next").get("job")
                if job:
                    # Jobs are not built yet. Whatever is asked for, nothing is started.
                    allowed = job.get("model_id") in MODELS
                    note = "This agent cannot run jobs yet." if allowed else "That model is not on this agent's list."
                    server.call("POST", f"/agents/jobs/{job.get('id')}/status", {"status": "failed", "note": note})
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    server.token = None        # the server forgot this machine; register again
                else:
                    print(f"The server answered {e.code}. Trying again.")
            except (OSError, ValueError) as e:
                print(f"Cannot reach the server ({e}). Trying again.")
            if args.once:
                break
            time.sleep(BEAT_SECONDS)
    except KeyboardInterrupt:
        pass
    finally:
        if server.token:
            try:
                server.call("POST", "/agents/heartbeat", {"status": "leaving", "job_id": None, "tokens_per_s": None})
                print("\nLeft the fleet.")
            except (OSError, ValueError):
                print("\nStopped. The server will mark this machine down in 20 seconds.")


if __name__ == "__main__":
    sys.exit(main())
