"""Load-tests one model on one rented GPU and prints rows for data/benchmarks.json.

This is NVIDIA's method (https://developer.nvidia.com/blog/llm-inference-benchmarking-how-much-does-your-llm-inference-cost):
send a fixed-size request from 1, 2, 4 ... people at once, and at each step record the time to the first token, the
time for each token after it, and the tokens a second the GPU produced in total.

It talks to any server with the OpenAI completions route, which is what vLLM gives. On the GPU machine:

    pip install vllm
    vllm serve unsloth/Meta-Llama-3.1-8B-Instruct --max-model-len 8192        # leave running; wait for "startup complete"

    python bench_gpu.py --gpu L4 --model-id llama-3.1-8b --bits 16 --sizes 500/125,1000/250,2000/500 > rows.json

Needs nothing but Python. Nothing is sent anywhere except to the server on this machine.
Every number it prints was measured in this run. It makes none up: a step where every request failed is left out.
"""
import argparse
import http.client
import json
import statistics
import sys
import threading
import time
from datetime import date
from urllib.parse import urlparse

WORD = " data"          # about one token in most tokenizers; the real count comes back from the server


def one_request(url, model, prompt, out_tokens, timeout):
    """Sends one request and returns (first_token_s, total_s, tokens_out, tokens_in), or None if it failed."""
    u = urlparse(url)
    con = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=timeout)
    body = json.dumps({"model": model, "prompt": prompt, "max_tokens": out_tokens, "temperature": 0, "stream": True,
                       "stream_options": {"include_usage": True},
                       "ignore_eos": True})          # vLLM: keep writing to max_tokens, so every request is the same size
    start = time.perf_counter()
    try:
        con.request("POST", u.path.rstrip("/") + "/v1/completions", body, {"Content-Type": "application/json"})
        res = con.getresponse()
        if res.status != 200:
            res.read()
            return None
        first = None
        chunks = tokens_out = tokens_in = 0
        for raw in res:
            line = raw.decode("utf-8", "replace").strip()
            if not line.startswith("data:"):
                continue
            data = line[5:].strip()
            if data == "[DONE]":
                break
            piece = json.loads(data)
            if piece.get("usage"):
                tokens_out = piece["usage"].get("completion_tokens") or tokens_out
                tokens_in = piece["usage"].get("prompt_tokens") or tokens_in
            if any(c.get("text") for c in piece.get("choices", [])):
                chunks += 1
                if first is None:
                    first = time.perf_counter()
        end = time.perf_counter()
        if first is None:
            return None
        return first - start, end - start, tokens_out or chunks, tokens_in
    except (OSError, ValueError, http.client.HTTPException):
        return None
    finally:
        con.close()


def step(url, model, prompt, out_tokens, at_once, seconds, timeout):
    """Keeps `at_once` requests going for `seconds`. Only requests that began and ended inside the window count."""
    done, lock, stop = [], threading.Lock(), threading.Event()
    failed = [0]

    def worker():
        while not stop.is_set():
            began = time.perf_counter()
            got = one_request(url, model, prompt, out_tokens, timeout)
            with lock:
                if got is None:
                    failed[0] += 1
                else:
                    done.append((began, *got))
            if got is None:
                time.sleep(0.2)

    threads = [threading.Thread(target=worker, daemon=True) for _ in range(at_once)]
    t0 = time.perf_counter()
    for t in threads:
        t.start()
    time.sleep(seconds)
    stop.set()
    for t in threads:
        t.join(timeout + 5)
    wall = time.perf_counter() - t0
    with lock:
        rows, bad = list(done), failed[0]
    if not rows:
        return None, bad
    first = statistics.median(r[1] for r in rows)
    # Time for each token after the first, as NVIDIA defines it: (whole reply - first token) / (tokens - 1).
    each = statistics.median((r[2] - r[1]) / max(1, r[3] - 1) for r in rows)
    return {"at_once": at_once, "first_token_ms": round(first * 1000, 2), "ms_per_token": round(each * 1000, 2),
            "tokens_per_s": round(sum(r[3] for r in rows) / wall, 2), "requests": len(rows), "failed": bad,
            "input_tokens_seen": int(statistics.median(r[4] for r in rows)) if rows[0][4] else None}, bad


def main():
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("--url", default="http://localhost:8000", help="the serving software's address")
    p.add_argument("--model", help="the name the server calls the model; read from the server if left out")
    p.add_argument("--model-id", required=True, help="our id for it in data/models.json, such as llama-3.1-8b")
    p.add_argument("--gpu", required=True, help="T4, L4, L40S, A100, H100, H200 or B200")
    p.add_argument("--gpu-count", type=int, default=1)
    p.add_argument("--bits", type=int, required=True, choices=(16, 8, 4), help="how the model is stored on this server")
    p.add_argument("--input-tokens", type=int, default=1000)
    p.add_argument("--output-tokens", type=int, default=250)
    p.add_argument("--sizes", help="several request sizes in one go, as in/out pairs: 500/125,1000/250,2000/500")
    p.add_argument("--memory-gb", type=int, help="the GPU's memory, if it is not the usual one for --gpu")
    p.add_argument("--where", default="Lightning AI Studio", help="where the machine was rented")
    p.add_argument("--levels", default="1,2,4,8,16,32,64,128,256", help="people at once, in steps")
    p.add_argument("--seconds", type=int, default=60, help="how long each step runs")
    p.add_argument("--timeout", type=int, default=300)
    p.add_argument("--who", default="the Vitals team", help="who ran this, for the source line")
    a = p.parse_args()

    model = a.model
    if not model:
        u = urlparse(a.url)
        con = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=30)
        con.request("GET", u.path.rstrip("/") + "/v1/models")
        model = json.loads(con.getresponse().read())["data"][0]["id"]
        con.close()
    engine = "vLLM"
    try:
        u = urlparse(a.url)
        con = (http.client.HTTPSConnection if u.scheme == "https" else http.client.HTTPConnection)(u.netloc, timeout=10)
        con.request("GET", u.path.rstrip("/") + "/version")
        engine = "vLLM " + json.loads(con.getresponse().read())["version"]
        con.close()
    except (OSError, ValueError, KeyError, http.client.HTTPException):
        pass
    memory = a.memory_gb or {"T4": 16, "L4": 24, "L40S": 48, "A100": 80, "H100": 80, "H200": 141, "B200": 180}.get(a.gpu)
    sizes = [tuple(int(x) for x in pair.split("/")) for pair in a.sizes.split(",")] if a.sizes else [(a.input_tokens, a.output_tokens)]
    rows = []
    for tokens_in, tokens_out in sizes:
        prompt = WORD * tokens_in
        print(f"Testing {model} on {a.gpu_count} x {a.gpu}: {tokens_in} tokens in, {tokens_out} out, {a.seconds} s a step.", file=sys.stderr)
        warm = one_request(a.url, model, prompt, tokens_out, a.timeout)
        if warm is None:
            sys.exit("The server did not answer a first request. Is it running, and is the model loaded?")
        print(f"  the server counts that prompt as {warm[3]} tokens", file=sys.stderr)
        for n in (int(x) for x in a.levels.split(",")):
            got, bad = step(a.url, model, prompt, tokens_out, n, a.seconds, a.timeout)
            if got is None:
                print(f"  {n:>4} at once: every request failed ({bad}). Stopping this size here.", file=sys.stderr)
                break
            print(f"  {n:>4} at once: first token {got['first_token_ms']:>9.2f} ms, each token {got['ms_per_token']:>7.2f} ms,"
                  f" {got['tokens_per_s']:>9.2f} tokens a second, {got['requests']} done, {got['failed']} failed", file=sys.stderr)
            # The same row shape as data/benchmarks.json, plus who, where and how.
            rows.append({"model_id": a.model_id, "chip_id": a.gpu, "gpu_count": a.gpu_count, "gpu_memory_gb": memory,
                         "precision": {16: "bf16", 8: "fp8", 4: "int4"}[a.bits],
                         "input_tokens": tokens_in, "output_tokens": tokens_out, "concurrency": n,
                         "ttft_ms": got["first_token_ms"], "itl_ms": got["ms_per_token"], "tokens_per_s": got["tokens_per_s"],
                         "requests": got["requests"], "failed": got["failed"], "seconds_per_step": a.seconds,
                         "date_read": date.today().isoformat(), "measured_by": a.who, "engine": engine,
                         "served_as": model, "where": f"{a.where}, {a.gpu_count} x {a.gpu} ({memory} GB)", "tool": "tools/bench_gpu.py",
                         "source_url": "https://github.com/emersoncortazar/eeg_submission/blob/scaffold/first-hour/docs/measurements.md"})
            if got["failed"] > got["requests"]:
                print("  more requests failed than finished: the GPU is past what it can carry. Stopping this size here.", file=sys.stderr)
                break
    # One row to a line, so the file can be read and checked a row at a time.
    print("[\n" + ",\n".join(json.dumps(r) for r in rows) + "\n]")



if __name__ == "__main__":
    main()
