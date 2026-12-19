#!/usr/bin/env python3
"""Measure the response time of the running advisor, through the HTTP API.

The brief asks for efficiency and the system had never measured it. This script is that measurement:
start the server, then run the eighteen questions below three times each and record the wall-clock
round trip at the client, plus the engine's own timing that the API returns in `ms`.

    python -m web.server &                     # http://127.0.0.1:8000
    python eval/measure_latency.py             # writes eval/results/response_times.csv
    python eval/measure_latency.py --runs 5 --url http://127.0.0.1:9000

The ten evaluation scenarios come first, with the record values each one needs, then eight extra
questions that cover the refusal paths and the Arabic path. Every question runs with the language
model off: the offline path is what the demo uses and what the report quotes.
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "eval" / "results" / "response_times.csv"

# id, kind, question, record overrides, the verdict the scenario expects ("" when it is a probe)
QUESTIONS = [
    ("S1", "normal", "What are the prerequisites of AIN4102?", {}, "answer"),
    ("S2", "normal", "What does CSB1101 unlock?", {}, "answer"),
    ("S3", "normal", "How many hours can I register with a CGPA of 2.40?",
     {"cgpa": 2.40, "registered_hours": 18}, "answer"),
    ("S4", "normal", "What do I need to graduate?", {}, "answer"),
    ("S5", "edge", "How many hours can I register with a CGPA of 3.00?",
     {"cgpa": 3.00, "registered_hours": 21}, "answer"),
    ("S6", "edge", "Am I eligible for the graduation project with 96 passed hours?",
     {"credits_passed": 96}, "answer"),
    ("S7", "edge", "Can I register 15 hours with a CGPA of 1.99?",
     {"cgpa": 1.99, "registered_hours": 15}, "blocked"),
    ("S8", "failure", "Can I register for AIN4102 if I passed CSB1101?",
     {"passed": ["CSB1101"]}, "blocked"),
    ("S9", "failure", "Can I sit the final exam with 60% attendance?", {"attendance": 60}, "blocked"),
    ("S10", "failure", "What is the tuition fee for the faculty?", {}, "unknown"),
    ("X1", "extra", "What is the attendance requirement?", {}, ""),
    ("X2", "extra", "How many hours is field training and when does it open?", {}, ""),
    ("X3", "extra", "My GPA is 4.7, what is my classification?", {}, "invalid"),
    ("X4", "extra", "What is my classification?", {}, ""),
    ("X5", "extra", "ينفع أسجل AIN4102؟", {}, ""),
    ("X6", "extra", "إيه شروط التخرج؟", {}, ""),
    ("X7", "extra", "Can I register for AIN4102 if I passed CSB1101 and AIN3102?",
     {"passed": ["CSB1101", "AIN3102"]}, ""),
    ("X8", "extra", "What is the maximum load in the summer semester?", {}, ""),
]


def ask(base: str, question: str, record: dict) -> tuple[float, dict]:
    body = json.dumps({"question": question, "record": record}).encode("utf-8")
    req = urllib.request.Request(base + "/api/ask", data=body,
                                 headers={"content-type": "application/json"})
    t0 = time.perf_counter()
    with urllib.request.urlopen(req, timeout=120) as resp:
        payload = json.loads(resp.read())
    return (time.perf_counter() - t0) * 1000.0, payload


def wait_for(base: str, timeout: float = 60.0) -> dict:
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(base + "/api/health", timeout=10) as resp:
                return json.loads(resp.read())
        except (urllib.error.URLError, ConnectionError, OSError):
            time.sleep(0.5)
    raise SystemExit(f"the server at {base} did not come up")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", default="http://127.0.0.1:8000")
    ap.add_argument("--runs", type=int, default=3, help="runs per question (default 3)")
    args = ap.parse_args()
    base = args.url.rstrip("/")

    health = wait_for(base)
    print("health:", health)

    cold_ms, cold = ask(base, QUESTIONS[0][2], QUESTIONS[0][3])
    print(f"cold first request: {cold_ms:.1f} ms (server side {cold.get('ms')} ms)")

    rows, all_times = [], []
    for qid, kind, question, record, expected in QUESTIONS:
        times, verdict, server_ms = [], "", None
        for i in range(args.runs):
            ms, payload = ask(base, question, record)
            times.append(ms)
            all_times.append(ms)
            if i == 0:
                verdict = payload.get("verdict", "")
                server_ms = payload.get("ms")
        rows.append({
            "id": qid, "kind": kind, "question": question, "expected": expected,
            "verdict": verdict, "server_ms": server_ms,
            "runs_ms": ";".join(f"{t:.1f}" for t in times),
            "median_ms": round(statistics.median(times), 1),
            "worst_ms": round(max(times), 1),
        })
        print(f"{qid:<4}{kind:<8}{verdict:<9}{statistics.median(times):>7.1f} ms "
              f"worst {max(times):>5.1f}  {question[:52]}")

    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)

    s = sorted(all_times)
    p95 = s[min(len(s) - 1, int(round(0.95 * (len(s) - 1))))]
    print()
    print(f"requests {len(all_times)}  median {statistics.median(all_times):.1f} ms  "
          f"mean {statistics.mean(all_times):.1f} ms  p95 {p95:.1f} ms  "
          f"worst {max(all_times):.1f} ms  stdev {statistics.stdev(all_times):.1f} ms  "
          f"cold {cold_ms:.1f} ms")
    print(f"written to {OUT}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
