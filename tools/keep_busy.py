"""Sends a steady stream of real questions to the fleet, so the board shows the GPUs working.

    python tools/keep_busy.py --server https://<the server> --at-once 4 --minutes 10

Each question goes through the same door as the "Send a job" screen (POST /jobs). The dispatcher
chooses the machine, a real model on that machine answers, and the speed shown is the one that
machine measured. Nothing here is simulated: stop this and the machines go idle.

--at-once is how many questions are in flight together. Keep it below the number of connected
GPUs if some should stay free for a deal. Ctrl-C stops it; questions already sent still finish.
Needs Python 3.9 or later and no packages.
"""
import argparse
import itertools
import json
import time
import urllib.error
import urllib.request

QUESTIONS = [
    "Explain in three sentences what a GPU does when it runs a language model.",
    "Write a short Python function that returns the n-th Fibonacci number.",
    "Summarize in two sentences why a data center keeps spare machines.",
    "Translate to Spanish: The server is ready and the job has started.",
    "List four things that affect how fast a model answers.",
    "Explain the difference between memory and compute on a graphics card.",
    "Write a haiku about a machine that never sleeps.",
    "What is a token, in the sense a language model uses the word?",
]


def call(method, url, body=None, passcode=""):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method, headers={
        "Content-Type": "application/json", "X-Desk-Passcode": passcode, "User-Agent": "vitals-keep-busy"})
    with urllib.request.urlopen(req, timeout=20) as res:
        return json.loads(res.read())


def main():
    ap = argparse.ArgumentParser(description="Keep the fleet answering real questions.")
    ap.add_argument("--server", required=True)
    ap.add_argument("--at-once", type=int, default=4, help="questions in flight together (default 4)")
    ap.add_argument("--minutes", type=float, default=10, help="how long to run (default 10)")
    ap.add_argument("--model", default="", help="only this model, for example llama3.2:1b; empty lets each machine use its own")
    ap.add_argument("--passcode", default="", help="the desk passcode, if the server has one")
    args = ap.parse_args()
    server, ends = args.server.rstrip("/"), time.time() + args.minutes * 60
    asked, open_ids, seen, sent = itertools.cycle(QUESTIONS), set(), set(), 0
    print(f"Sending real questions to {server}, {args.at_once} at once, for {args.minutes:g} minutes. Ctrl-C to stop.")
    try:
        while time.time() < ends:
            try:
                for _ in range(args.at_once - len(open_ids)):          # top the stream back up
                    body = {"kind": "answer", "prompt": next(asked), "copies": 1}
                    if args.model:
                        body["model_id"] = args.model
                    open_ids.update(call("POST", server + "/jobs", body, args.passcode)["job_ids"])
                    sent += 1
                for j in call("GET", server + "/jobs", None, args.passcode).get("jobs", []):
                    if j.get("id") in open_ids and j.get("status") in ("stopped", "failed"):
                        open_ids.discard(j["id"])
                        if j["id"] not in seen:
                            seen.add(j["id"])
                            speed = j.get("tokens_per_s")
                            print(f"  job {j['id']}: {j.get('machine') or 'no machine'}, "
                                  + (f"{speed:.0f} tokens a second" if isinstance(speed, (int, float)) else j.get("note") or j["status"]))
            except (urllib.error.URLError, TimeoutError, KeyError, ValueError) as e:
                print("  the server did not answer this time:", e)
            time.sleep(1)
    except KeyboardInterrupt:
        pass
    print(f"Stopped. {sent} questions sent, {len(seen)} answered so far.")


if __name__ == "__main__":
    main()
