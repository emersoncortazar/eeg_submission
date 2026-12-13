#!/usr/bin/env python3
"""The Vitals agent. Run it on a machine to add that machine to the fleet.

    python tools/agent.py --server http://localhost:8000 --name "Tin's machine" --code <join code>

What it does:
  1. Finds this machine's chip and memory and registers with the server.
  2. Tests each local model on startup and after rejoining a server that lost its registration.
  3. Sends a heartbeat every 5 seconds and asks for jobs. A job loads a model and keeps
     it serving until told to stop, or runs the small training task written in this file.
Ctrl-C unloads the model and leaves cleanly.

Safety rules, not optional:
  - It only ever calls out to the server. It opens no ports.
  - It will only ever serve a model named in MODELS below. It never runs a command,
    a script or a download address that the server sends. The only things a job can
    do are load, question or unload one of those models, and run the training task
    below for a number of seconds. The server chooses when and how long, never what.

Needs Python 3.9 or later and no packages. To serve models it needs Ollama running on
this machine with at least one model from MODELS downloaded (for example: ollama pull llama3.2:1b).
"""
import argparse
import json
import math
import os
import platform
import random
import re
import secrets
import signal
import statistics
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

# The only models this agent is willing to serve. A starting list for the team to confirm (task T45).
MODELS = ["llama3.2:1b", "llama3.2:3b", "qwen2.5:0.5b", "qwen2.5:1.5b", "gemma2:2b", "phi3:mini"]
BEAT_SECONDS = 5
USABLE_SHARE = 0.70      # assumption: share of a machine's memory a model can use (no separate GPU memory)
RUNS = 3                 # each speed is the median of this many requests
TRY_MAX_CHARS = 500      # "Try it" is one line, not a conversation
TRY_MAX_TOKENS = 200
ASK_MAX_CHARS = 2000     # a question sent through the dispatcher
TRAIN_MAX_SECONDS = 300  # the longest the training task will run, whatever the server asks

_TEXT = ("A warehouse receives goods from suppliers, stores them on shelves, and sends them out when "
         "customers order. Staff record every arrival and every departure so the count stays correct. ")
# Two request sizes: a short prompt with a short answer, a long prompt with a longer answer.
SIZES = [("short", "Reply with one short sentence about the weather.", 32),
         ("long", _TEXT * 20 + "\nSummarize the text above in a few sentences.", 128)]


# ---------- the training task ----------

def train_task(seconds, should_stop=lambda: False, clock=time.monotonic, progress=None):
    """Trains a very small network to fit a curve, for a number of seconds. Returns what it did.

    One hidden layer of 16, trained by plain gradient descent on y = sin(3x), in ordinary Python
    with no packages. It runs on the processor, not the graphics chip, so steps a second compare
    machines; they are not a GPU benchmark. The same task is written in the join page for browsers.
    About once a second, progress gets the speed over the last second, so a slowdown shows at once.
    """
    rng = random.Random(0)
    H, B, LR = 16, 16, 0.05
    w1 = [rng.uniform(-1, 1) for _ in range(H)]
    b1 = [0.0] * H
    w2 = [rng.uniform(-0.5, 0.5) for _ in range(H)]
    b2 = 0.0
    losses, steps, start = [], 0, clock()
    end, next_check = start + seconds, start + 1
    told_at, told_steps = start, 0
    while True:
        gw1, gb1, gw2, gb2, loss = [0.0] * H, [0.0] * H, [0.0] * H, 0.0, 0.0
        for _ in range(B):
            x = rng.uniform(-1, 1)
            h = [math.tanh(w1[i] * x + b1[i]) for i in range(H)]
            err = sum(w2[i] * h[i] for i in range(H)) + b2 - math.sin(3 * x)
            loss += err * err
            gb2 += err
            for i in range(H):
                gw2[i] += err * h[i]
                d = err * w2[i] * (1 - h[i] * h[i])
                gw1[i] += d * x
                gb1[i] += d
        for i in range(H):
            w1[i] -= LR * gw1[i] / B
            b1[i] -= LR * gb1[i] / B
            w2[i] -= LR * gw2[i] / B
        b2 -= LR * gb2 / B
        steps += 1
        losses.append(loss / B)
        now = clock()
        if now >= end:
            break
        if now >= next_check:
            next_check = now + 1
            if progress:
                progress({"steps_per_s": round((steps - told_steps) / max(now - told_at, 1e-9), 1),
                          "seconds_done": round(now - start, 1), "seconds_total": round(seconds, 1),
                          "error": round(sum(losses[-50:]) / len(losses[-50:]), 4)})
                told_at, told_steps = now, steps
            if should_stop():
                break
    took = max(clock() - start, 1e-9)
    n = max(1, min(50, len(losses) // 4))
    return {"steps": steps, "seconds": round(took, 1), "steps_per_s": round(steps / took, 1),
            "loss_start": round(sum(losses[:n]) / n, 4), "loss_end": round(sum(losses[-n:]) / n, 4)}


# ---------- finding out what this machine is ----------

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


def graphics():
    """The graphics chip's name as Windows records it, or None. Only a name: it says nothing about speed."""
    if platform.system() != "Windows":
        return None
    try:
        import winreg
        base = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base + r"\0000") as k:
            return str(winreg.QueryValueEx(k, "DriverDesc")[0]).strip() or None
    except OSError:
        return None


class Gauge:
    """How hard this machine is working right now. Anything that cannot be read is left out, never guessed."""
    def __init__(self, has_nvidia=False):
        self.has_nvidia, self.before = has_nvidia, self.ticks()

    @staticmethod
    def ticks():
        """(busy, total) processor time since the machine started, or None."""
        try:
            if platform.system() == "Windows":
                import ctypes
                idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
                if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
                    return None
                total = kernel.value + user.value          # Windows counts idle time inside kernel time
                return total - idle.value, total
            if platform.system() == "Linux":
                with open("/proc/stat") as f:
                    n = [int(x) for x in f.readline().split()[1:9]]
                return sum(n) - n[3] - n[4], sum(n)
        except (OSError, ValueError, IndexError, AttributeError):
            pass
        return None

    def processor_pct(self):
        """Share of the whole processor in use since the last reading."""
        if platform.system() == "Darwin":                  # the second sample is the current one; the first is since boot
            lines = [x for x in (run(["top", "-l", "2", "-n", "0", "-s", "1"]) or "").splitlines() if x.startswith("CPU usage")]
            try:
                return round(100 - float(lines[-1].split(",")[-1].split("%")[0]), 1)
            except (IndexError, ValueError):
                return None
        was, self.before = self.before, self.ticks()
        if not was or not self.before or self.before[1] <= was[1]:
            return None
        return round(100 * (self.before[0] - was[0]) / (self.before[1] - was[1]), 1)

    @staticmethod
    def memory_pct():
        try:
            if platform.system() == "Windows":
                import ctypes
                buf = (ctypes.c_ulong * 16)()              # MEMORYSTATUSEX is 64 bytes; the second field is the share in use
                buf[0] = 64
                return float(buf[1]) if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(buf)) else None
            if platform.system() == "Linux":
                with open("/proc/meminfo") as f:
                    kb = {x.split(":")[0]: int(x.split()[1]) for x in f}
                return round(100 * (1 - kb["MemAvailable"] / kb["MemTotal"]), 1)
            if platform.system() == "Darwin":
                free = run(["memory_pressure", "-Q"])      # "System-wide memory free percentage: 61%"
                return 100 - float(free.rsplit(":", 1)[1].strip(" %")) if free else None
        except (OSError, ValueError, KeyError, IndexError, AttributeError):
            pass
        return None

    def read(self):
        got = {"processor_pct": self.processor_pct(), "memory_pct": self.memory_pct()}
        if self.has_nvidia:
            out = run(["nvidia-smi", "--query-gpu=utilization.gpu,memory.used,memory.total,temperature.gpu",
                       "--format=csv,noheader,nounits"])
            try:
                busy, used, total, heat = [x.strip() for x in out.splitlines()[0].split(",")]
                got.update(gpu_pct=float(busy), gpu_memory_pct=round(100 * float(used) / float(total), 1), gpu_temp_c=float(heat))
            except (AttributeError, IndexError, ValueError, ZeroDivisionError):
                pass
        return {k: v for k, v in got.items() if v is not None}


def detect():
    """Reports exactly what was found. Anything not found is reported as unknown, never guessed."""
    found = {"os": f"{platform.system()} {platform.release()}".strip() or "unknown",
             "chip": processor() or "unknown", "memory_gb": memory_gb(), "has_nvidia": False,
             "specs": {k: v for k, v in (("processor", processor()), ("cores", os.cpu_count()), ("graphics", graphics())) if v}}
    gpu = run(["nvidia-smi", "--query-gpu=name,memory.total", "--format=csv,noheader,nounits"])
    if gpu:
        try:
            name, mib = [x.strip() for x in gpu.splitlines()[0].split(",")]
            found.update(chip=name, memory_gb=round(int(mib) * 1.048576 / 1000, 1), has_nvidia=True)   # MiB to GB
            found["specs"]["graphics"] = name
        except ValueError:
            pass      # keep the processor and system memory; do not guess the GPU
    return found


# ---------- talking to the two things it talks to ----------

def http(method, url, body=None, headers=None, timeout=10):
    req = urllib.request.Request(url, method=method, data=None if body is None else json.dumps(body).encode())
    req.add_header("Content-Type", "application/json")
    for k, v in (headers or {}).items():
        req.add_header(k, v)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


class Ollama:
    """The serving software on this same machine. Requests and field names follow its API docs."""
    NAME = "Ollama"

    def __init__(self, address="http://localhost:11434"):
        self.address = address.rstrip("/")

    def downloaded(self):
        """{name: size} for models on the fixed list that are downloaded. Empty if it is not running."""
        try:
            models = http("GET", self.address + "/api/tags", timeout=3).get("models", [])
        except (OSError, ValueError):
            return {}
        have = {m.get("name"): m.get("size") for m in models}
        return {m: have[m] for m in MODELS if m in have}

    def generate(self, model, prompt, max_tokens):
        return http("POST", self.address + "/api/generate", timeout=600, body={
            "model": model, "prompt": prompt, "stream": False, "keep_alive": "24h",
            "options": {"num_predict": max_tokens}})

    def load(self, model):       # an empty prompt loads the model into memory
        return http("POST", self.address + "/api/generate", {"model": model, "keep_alive": "24h"}, timeout=600)

    def runs_on(self, model):
        """"gpu" when at least half of the loaded model is in GPU memory, else "processor". None if it is not loaded."""
        try:
            for m in http("GET", self.address + "/api/ps", timeout=3).get("models", []):
                if m.get("name") == model and m.get("size"):
                    return "gpu" if (m.get("size_vram") or 0) * 2 >= m["size"] else "processor"
        except (OSError, ValueError):
            pass
        return None

    def unload(self, model):     # an empty prompt with keep_alive 0 unloads it
        return http("POST", self.address + "/api/generate", {"model": model, "keep_alive": 0}, timeout=60)


class Llama:
    """llama.cpp's own small server, for a machine that joined with the pasted line. It serves one model file, on this
    machine only, and answers in the same shape as Ollama above so the rest of the agent does not need to know which it is."""
    NAME = "llama.cpp"

    def __init__(self, program, model_file, model, port=11435):
        self.program, self.file, self.model, self.port = program, model_file, model, port
        self.address, self.log, self.process = f"http://127.0.0.1:{port}", model_file + ".log", None
        self.key = secrets.token_urlsafe(24)     # without it, any web page open on this machine could use the model
        self.where = None                        # "gpu" or "processor", once one of them has answered correctly

    def downloaded(self):
        ready = self.model in MODELS and os.path.isfile(self.program) and os.path.isfile(self.file)
        return {self.model: os.path.getsize(self.file)} if ready else {}

    def has_gpu(self):
        """True when the program lists a graphics chip it can use."""
        try:
            out = subprocess.run([self.program, "--list-devices"], capture_output=True, text=True, timeout=60, errors="replace")
        except (OSError, subprocess.SubprocessError):
            return False
        return bool(re.search(r"^\s*(Vulkan|MTL|Metal|CUDA|ROCm|SYCL)\w*:", out.stdout + out.stderr, re.M))

    def load(self, model):
        """Starts the model on the graphics chip, and keeps it there only if it answers a known question correctly.
        Some graphics drivers run a model fast and wrong. Then it starts again on the processor."""
        if self.process and self.process.poll() is None:
            return
        tries = [self.where] if self.where else (["gpu"] if self.has_gpu() else []) + ["processor"]
        for where in tries:
            try:
                self.start(where)
                if "paris" in self.ask("What is the capital of France? Answer in one word.", 12)["response"].lower():
                    self.where = where
                    return
            except (OSError, ValueError, KeyError):
                pass
            self.close()
        raise OSError("the model did not answer correctly on this machine; see " + self.log)

    def start(self, where):
        with open(self.log, "wb") as log:
            self.process = subprocess.Popen([self.program, "-m", self.file, "--host", "127.0.0.1", "--port", str(self.port),
                                             "-c", "4096", "--api-key", self.key] + (["-ngl", "99"] if where == "gpu" else ["--device", "none"]),
                                            stdin=subprocess.DEVNULL, stdout=log, stderr=log)
        for _ in range(240):
            if self.process.poll() is not None:
                raise OSError("the model program stopped; see " + self.log)
            try:
                http("GET", self.address + "/health", timeout=2)
                return
            except (OSError, ValueError):       # 503 while the model is still loading
                time.sleep(0.5)
        raise OSError("the model took too long to load")

    def ask(self, prompt, max_tokens):
        got = http("POST", self.address + "/v1/chat/completions", timeout=600, headers={"Authorization": "Bearer " + self.key}, body={
            "messages": [{"role": "user", "content": prompt}], "max_tokens": max_tokens, "cache_prompt": False})
        t = got.get("timings") or {}
        read_ms, write_ms = t.get("prompt_ms") or 0, t.get("predicted_ms") or 0
        return {"response": got["choices"][0]["message"].get("content") or "",
                "prompt_eval_count": t.get("prompt_n") or 0, "prompt_eval_duration": read_ms * 1e6,
                "eval_count": t.get("predicted_n") or 0, "eval_duration": write_ms * 1e6, "total_duration": (read_ms + write_ms) * 1e6}

    def generate(self, model, prompt, max_tokens):
        self.load(model)
        return self.ask(prompt, max_tokens)

    def runs_on(self, model):
        return self.where

    def unload(self, model):
        pass                     # small, and slow to start again, so it stays loaded until the agent leaves

    def close(self):
        if self.process and self.process.poll() is None:
            self.process.terminate()
            try:
                self.process.wait(5)
            except subprocess.TimeoutExpired:
                self.process.kill()


def speed(reply):
    """Timings from one generate reply. Durations arrive in nanoseconds."""
    n, ns = reply.get("eval_count") or 0, reply.get("eval_duration") or 0
    if not n or not ns:
        return None
    return {"input_tokens": reply.get("prompt_eval_count") or 0, "output_tokens": n,
            "ms_per_token": ns / n / 1e6, "tokens_per_s": n / ns * 1e9,
            "first_token_s": (reply.get("prompt_eval_duration") or 0) / 1e9,
            "requests_per_s": 1e9 / reply["total_duration"] if reply.get("total_duration") else None}


class Agent:
    def __init__(self, server, machine, ollama, say=print, skip_test=False):
        self.server, self.machine, self.ollama, self.say = server.rstrip("/"), machine, ollama, say
        self.token = None
        self.refused = False         # True once the server turns the join code down
        self.lock = threading.Lock()
        self.skip_test = skip_test
        self.test_pending = False
        self.state = {"status": "idle", "job_id": None, "tokens_per_s": None}
        self.serving = None          # {"job_id": ..., "model": ...} while a model is loaded for a deal
        self.waiting = []            # jobs that arrived while a training task was running
        self.stopping = threading.Event()
        self.gauge = Gauge(machine.get("has_nvidia", False))
        self.task = {}               # what the current task reports about itself: its speed, time and error
        self.where = None            # "gpu" or "processor": where Ollama last ran a model here
        self.model = None            # the model behind the latest tokens_per_s

    # -- the server --

    def call(self, method, path, body=None, *, token=None):
        token = self.token if token is None else token
        return http(method, self.server + path, body, {"X-Agent-Token": token} if token else None)

    def register(self):
        got = http("POST", self.server + "/agents/register", self.machine)
        with self.lock:
            self.token = got["agent_token"]
            self.test_pending = not self.skip_test
        self.say(f"Registered as machine {got['machine_id']}.")

    def set(self, **changes):
        with self.lock:
            self.state.update(changes)

    def beat(self):
        """One heartbeat. Registers first if the server does not know this machine."""
        try:
            if not self.token:
                self.register()
            with self.lock:
                body = dict(self.state)
                task = dict(self.task)
            body["live"] = {**self.gauge.read(), **({"runs_on": self.where} if self.where else {}), **task, **({"model": self.model} if body["tokens_per_s"] else {})}
            self.call("POST", "/agents/heartbeat", body)
            return True
        except urllib.error.HTTPError as e:
            if e.code == 401:
                with self.lock:
                    self.token = None    # the server forgot this machine; register again next time
            elif e.code == 403:
                self.refused = True
                self.say("The server did not accept the join code.")
            else:
                self.say(f"The server answered {e.code}. Trying again.")
        except (OSError, ValueError) as e:
            self.say(f"Cannot reach the server ({e}). Trying again.")
        return False

    def beat_forever(self):
        """Runs beside the work, so a long model load never looks like a closed lid."""
        while not self.stopping.wait(BEAT_SECONDS):
            self.beat()

    def report(self, job_id, status, **more):
        try:
            self.call("POST", f"/agents/jobs/{job_id}/status", {"status": status, **more})
        except (OSError, ValueError) as e:
            self.say(f"Could not report job {job_id} as {status} ({e}).")

    # -- the speed test --

    def usable_gb(self):
        mem = self.machine.get("memory_gb")
        if mem is None:
            return None
        return mem if self.machine.get("has_nvidia") else round(mem * USABLE_SHARE, 1)

    def test_when_idle(self):
        """Only the main loop runs models. A heartbeat can request another test even during this one."""
        with self.lock:
            if (not self.test_pending or not self.token or self.stopping.is_set() or self.serving
                    or self.waiting or self.state["status"] != "idle" or self.state["job_id"] is not None):
                return
            token = self.token
            self.test_pending = False
        sent = self.self_test(token)
        if sent and self.token == token:
            self.say(f"Speed test done. {sent} results sent.")

    def self_test(self, token=None):
        """Serves each model that should fit, measures it at two request sizes, and reports each result."""
        token = token or self.token
        have, room, sent = self.ollama.downloaded(), self.usable_gb(), 0
        if not have:
            self.say("No models to test. Start Ollama and download one, for example: ollama pull " + MODELS[0])
            return 0
        self.set(status="testing")
        try:
            for model, size in have.items():
                if self.stopping.is_set() or self.token != token:
                    break
                size_gb = size / 1e9 if isinstance(size, (int, float)) else None
                if room is not None and size_gb is not None and size_gb > room:
                    self.say(f"{model}: skipped. It is {size_gb:.1f} GB and about {room} GB is usable here.")
                    continue
                try:
                    self.ollama.generate(model, "Say hello.", 8)                 # warm up; result discarded
                    for label, prompt, max_tokens in SIZES:
                        if self.token != token:
                            break
                        runs = [speed(self.ollama.generate(model, f"Request {i + 1}.\n{prompt}", max_tokens))
                                for i in range(RUNS)]                           # the number keeps each prompt uncached
                        if self.token != token:
                            break
                        runs = [r for r in runs if r]
                        if not runs:
                            self.say(f"{model}, {label}: no timing came back.")
                            continue
                        mid = {k: statistics.median(r[k] for r in runs) for k in runs[0] if runs[0][k] is not None}
                        self.call("POST", "/measurements", {
                            "model_id": model, "input_tokens": round(mid["input_tokens"]),
                            "output_tokens": round(mid["output_tokens"]), "batch": 1,
                            "ms_per_token": round(mid["ms_per_token"], 2), "first_token_s": round(mid["first_token_s"], 3),
                            "requests_per_s": round(mid["requests_per_s"], 4) if "requests_per_s" in mid else None,
                            "source": "measured",
                            "source_note": f"agent self-test, {label} request, median of {len(runs)}, served by {self.ollama.NAME}"},
                            token=token)
                        sent += 1
                        self.say(f"{model}, {label}: {mid['tokens_per_s']:.1f} tokens a second.")
                    self.where = self.ollama.runs_on(model) or self.where
                    self.ollama.unload(model)
                except (OSError, ValueError, KeyError) as e:
                    self.say(f"{model}: did not load or did not answer ({e}).")
        finally:
            self.set(status="running" if self.serving else "idle")
        return sent

    # -- jobs --

    def handle(self, job):
        """A job can do exactly three things: load, question or unload a model from MODELS."""
        kind, job_id = job.get("kind"), job.get("id")
        if kind == "serve":
            model = job.get("model_id")
            if model not in MODELS:
                return self.report(job_id, "failed", note="That model is not on this agent's list.")
            if model not in self.ollama.downloaded():
                return self.report(job_id, "failed", note="That model is not downloaded on this machine.")
            try:
                if self.serving:
                    self.ollama.unload(self.serving["model"])
                self.set(status="loading", job_id=job_id, tokens_per_s=None)
                self.report(job_id, "loading")
                self.ollama.load(model)
                self.where = self.ollama.runs_on(model) or self.where
                self.serving = {"job_id": job_id, "model": model}
                self.set(status="running")
                self.report(job_id, "running")
                self.say(f"Serving {model} for job {job_id}.")
            except (OSError, ValueError) as e:
                self.serving = None
                self.set(status="idle", job_id=None)
                self.report(job_id, "failed", note=f"The model did not load ({e}).")
        elif kind == "try":
            if not self.serving:
                return self.report(job_id, "failed", note="Nothing is being served on this machine.")
            try:
                reply = self.ollama.generate(self.serving["model"], str(job.get("prompt") or "")[:TRY_MAX_CHARS], TRY_MAX_TOKENS)
                s = speed(reply)
                tps = round(s["tokens_per_s"], 1) if s else None
                self.model = self.serving["model"]
                self.set(tokens_per_s=tps)
                self.report(job_id, "stopped", reply=reply.get("response", ""), tokens_per_s=tps)
            except (OSError, ValueError) as e:
                self.report(job_id, "failed", note=f"The model did not answer ({e}).")
        elif kind == "train":
            self.train(job_id, job.get("seconds"))
        elif kind == "answer":
            self.answer(job_id, job.get("model_id"), job.get("prompt"))
        elif kind == "stop":
            self.stop_serving()
        else:
            self.report(job_id, "failed", note="That is not a kind of job this agent runs.")

    def answer(self, job_id, model, prompt):
        """One question sent through the dispatcher, answered with a model this machine already has."""
        if model not in MODELS:
            return self.report(job_id, "failed", note="That model is not on this agent's list.")
        if model not in self.ollama.downloaded():
            return self.report(job_id, "failed", note="That model is not downloaded on this machine.")
        was = dict(self.state)
        self.set(status="running", job_id=job_id)
        self.report(job_id, "running")
        try:
            reply = self.ollama.generate(model, str(prompt or "")[:ASK_MAX_CHARS], TRY_MAX_TOKENS)
            s = speed(reply)
            tps = round(s["tokens_per_s"], 1) if s else None
            self.model = model
            self.where = self.ollama.runs_on(model) or self.where
            self.set(tokens_per_s=tps)
            self.report(job_id, "stopped", reply=reply.get("response", ""), tokens_per_s=tps)
            self.say(f"Answered job {job_id} with {model}" + (f" at {tps} tokens a second." if tps else "."))
            if not self.serving:
                self.ollama.unload(model)       # nothing else needs it, so give the memory back
        except (OSError, ValueError) as e:
            self.report(job_id, "failed", note=f"The model did not answer ({e}).")
        finally:
            self.set(status=was["status"], job_id=was["job_id"])

    def train(self, job_id, seconds):
        """Runs the training task written in this file. The server only says for how long."""
        if self.serving:
            return self.report(job_id, "failed", note="This machine is serving a model.")
        if not isinstance(seconds, (int, float)) or seconds <= 0:
            return self.report(job_id, "failed", note="The task needs a length in seconds.")
        seconds = min(float(seconds), TRAIN_MAX_SECONDS)
        self.set(status="training", job_id=job_id, tokens_per_s=None)
        self.report(job_id, "running")
        self.say(f"Training for {seconds:.0f} seconds (job {job_id}).")

        told, over = threading.Event(), threading.Event()

        def listen():            # beside the training, so a slow answer from the server never slows the task
            while not over.is_set():
                try:
                    job = self.call("GET", "/agents/jobs/next").get("job")
                except (OSError, ValueError):
                    job = None
                if job and job.get("kind") == "stop" and job.get("id") == job_id:
                    told.set()
                elif job:
                    self.waiting.append(job)
                over.wait(1)

        listener = threading.Thread(target=listen, daemon=True)
        listener.start()
        try:
            got = train_task(seconds, lambda: told.is_set() or self.stopping.is_set(), progress=lambda p: setattr(self, "task", {**p, "runs_on": "processor"}))
            note = f"plain Python on the processor, {got['steps']} steps, error {got['loss_start']} to {got['loss_end']}"
            self.report(job_id, "stopped", steps_per_s=got["steps_per_s"], note=note)
            self.say(f"Trained {got['steps']} steps in {got['seconds']} s: {got['steps_per_s']} steps a second.")
        except Exception as e:      # a failed task must not take the agent down
            self.report(job_id, "failed", note=f"The training task failed ({e}).")
        finally:
            over.set()
            listener.join()      # a job handed out at the last moment is kept, not lost
            self.task = {}
            self.set(status="running" if self.serving else "idle", job_id=self.serving["job_id"] if self.serving else None)

    def stop_serving(self):
        if not self.serving:
            return
        done, self.serving = self.serving, None
        try:
            self.ollama.unload(done["model"])
        except (OSError, ValueError):
            pass
        self.set(status="idle", job_id=None, tokens_per_s=None)
        self.report(done["job_id"], "stopped")
        self.say(f"Stopped serving {done['model']}.")

    def poll(self):
        try:
            job = self.call("GET", "/agents/jobs/next").get("job") if self.token else None
        except (OSError, ValueError):
            return
        if job:
            self.handle(job)
        elif not self.waiting:
            self.test_when_idle()
        while self.waiting:
            self.handle(self.waiting.pop(0))

    def leave(self):
        self.stopping.set()
        self.stop_serving()
        getattr(self.ollama, "close", lambda: None)()
        if self.token:
            try:
                self.call("POST", "/agents/heartbeat", {"status": "leaving", "job_id": None, "tokens_per_s": None})
                self.say("Left the fleet.")
            except (OSError, ValueError):
                self.say("Stopped. The server will mark this machine down in 20 seconds.")


def main():
    ap = argparse.ArgumentParser(description="Add this machine to the Vitals fleet.")
    ap.add_argument("--server", required=True, help="the server's address, for example http://localhost:8000")
    ap.add_argument("--name", required=True, help="what to call this machine, for example \"Tin's machine\"")
    ap.add_argument("--code", default="", help="the join code the team gave you")
    ap.add_argument("--ollama", default="http://localhost:11434", help="where Ollama listens on this machine")
    ap.add_argument("--llama", nargs=3, metavar=("PROGRAM", "FILE", "MODEL"),
                    help="serve this one model file with llama.cpp's llama-server instead of Ollama")
    ap.add_argument("--skip-test", action="store_true", help="skip speed tests at startup and after reconnecting")
    ap.add_argument("--once", action="store_true", help="register, send one heartbeat, and leave (for checking)")
    args = ap.parse_args()

    ollama = Llama(*args.llama) if args.llama else Ollama(args.ollama)
    machine = {"name": args.name, "join_code": args.code, **detect(), "models_available": list(ollama.downloaded())}
    mem = "unknown" if machine["memory_gb"] is None else f"{machine['memory_gb']} GB"
    print(f"This machine: {machine['chip']}, {mem} memory, {machine['os']}")
    print("Models ready to serve:", ", ".join(machine["models_available"]) or "none found")

    agent = Agent(args.server, machine, ollama, skip_test=args.skip_test)

    def closed(*_):              # closing the window leaves as cleanly as Ctrl-C
        raise KeyboardInterrupt
    for name in ("SIGHUP", "SIGTERM", "SIGBREAK"):
        if hasattr(signal, name):
            signal.signal(getattr(signal, name), closed)
    try:
        while not agent.beat():
            if agent.refused:
                return 3             # trying the same code again cannot help; the join scripts ask for another
            if args.once:
                return 1
            time.sleep(BEAT_SECONDS)
        if args.once:
            return 0
        threading.Thread(target=agent.beat_forever, daemon=True).start()
        print(f"Sending a heartbeat every {BEAT_SECONDS} seconds. Ctrl-C to leave.")
        agent.test_when_idle()
        while True:
            agent.poll()
            time.sleep(BEAT_SECONDS)
    except KeyboardInterrupt:
        print()
    finally:
        agent.leave()
    return 0


if __name__ == "__main__":
    sys.exit(main())
