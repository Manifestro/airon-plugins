#!/usr/bin/env python3
"""Follow Airon jobs: one line per event, for a tool that wakes the agent on each line.

    python3 -u watch_jobs.py DY-40/2 DY-41/1
    python3 -u watch_jobs.py --file jobs.txt

With --file the names (separated by spaces or lines) are read again on every look, so another job
is followed by rewriting the file. Events: a new status or stage (with the error), a shard's new
status, every N steps, a new best checkpoint, no new step for some minutes in training. A request
that fails is a line too: silence must not look like good news. Ends when every job is over.

Standard library only, with the same server and key as the `airon` command.
"""

from __future__ import annotations

import argparse
import sys
import time
import urllib.parse
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from loop import ApiError, call

OVER = {"done", "failed", "killed", "stopped"}


def events(
    view: dict[str, Any], seen: dict[str, Any], now: float, every: int, stall: float
) -> list[str]:
    """What is new in a job's status since `seen`, which is brought up to date."""
    out = []
    attempt = (view.get("attempts") or [{}])[-1]
    progress = attempt.get("progress") or {}
    status, stage = view.get("status"), attempt.get("stage")
    state = (status, stage, attempt.get("attempt"))
    if state != seen.get("state"):
        error = attempt.get("error") or {}
        why = str(error.get("message") or "") if isinstance(error, dict) else str(error)
        line = " ".join(x for x in ("status", str(status), stage or "") if x)
        if why and status in ("held", "failed", "killed"):
            line += ": " + " ".join(why.split())[:200]
        out.append(line)
        seen.update(state=state, moved=now, stalled=False)
    before, shards = seen.get("shards", {}), {}
    for shard in view.get("shards") or []:
        name = str(shard.get("job") or shard.get("shard"))
        shards[name] = shard.get("status")
        if name in before and before[name] != shards[name]:
            out.append(f"shard {name} {shards[name]}")
    seen["shards"] = shards
    step = int(progress.get("step") or 0)
    if step != seen.get("step"):
        if step and every and step // every != (seen.get("step") or 0) // every:
            rate = progress.get("steps_per_sec")
            left = attempt.get("eta_seconds")
            total = progress.get("total_steps") or progress.get("total")
            out.append(
                f"step {step}"
                + (f" of {total}" if total else "")
                + (f", {rate:.2f} steps/s" if isinstance(rate, (int, float)) else "")
                + (f", about {left / 60:.0f} min left" if left else "")
            )
        seen.update(step=step, moved=now, stalled=False)
    elif status == "running" and stage == "train" and not seen.get("stalled"):
        if now - seen.get("moved", now) >= stall:
            out.append(f"STALL: no new step for {stall / 60:.0f} min (at step {step})")
            seen["stalled"] = True
    best = ((view.get("checkpoints") or {}).get("best") or {}).get("step")
    if best is not None and best != seen.get("best"):
        out.append(f"new best checkpoint at step {best}")
        seen["best"] = best
    return out


def say(text: str) -> None:
    print(f"{time.strftime('%H:%M')} {text}", flush=True)


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="watch_jobs.py", description="Follow Airon jobs.")
    parser.add_argument("jobs", nargs="*", help="DY-40/2, or DY-40/2.3 for a shard")
    parser.add_argument("--file", help="a file with the jobs, read again on every look")
    parser.add_argument("--every", type=int, default=500, help="a line every N steps (500)")
    parser.add_argument("--stall", type=float, default=6, help="minutes without a step (6)")
    parser.add_argument("--poll", type=float, default=60, help="seconds between looks (60)")
    args = parser.parse_args(argv)
    if not args.jobs and not args.file:
        parser.error("name the jobs, or a --file that lists them")
    seen: dict[str, dict[str, Any]] = {}
    while True:
        jobs = list(args.jobs)
        if args.file:
            try:
                jobs += Path(args.file).read_text(encoding="utf-8").split()
            except OSError as exc:
                say(f"watch error: {exc}")
        over = bool(jobs)
        for job in dict.fromkeys(jobs):
            try:
                view = call("GET", f"/v1/jobs/{urllib.parse.quote(job, safe='/')}/status")
                for line in events(
                    view, seen.setdefault(job, {}), time.time(), args.every, args.stall * 60
                ):
                    say(f"{job} {line}")
                over = over and view.get("status") in OVER
            except ApiError as exc:
                over = False
                say(f"{job} watch error: {exc}")
            except Exception as exc:  # an answer of an unknown shape must not end the watch
                over = False
                say(f"{job} watch error: {type(exc).__name__}: {exc}")
        if over:
            say("every job is over; the watch ends")
            return 0
        time.sleep(args.poll)


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except KeyboardInterrupt:
        sys.exit(130)
