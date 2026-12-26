"""The watcher: one line per event, and never silent about a failed request."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "plugins" / "airon" / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("watch_jobs", SCRIPTS / "watch_jobs.py")
watch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(watch)


def view(status="running", stage="train", step=0, best=None, error=None, **more):
    progress = {"step": step, "steps_per_sec": 2.0, "total_steps": 2000}
    attempt = {"attempt": 1, "stage": stage, "progress": progress, "error": error}
    return {
        "status": status,
        "attempts": [attempt],
        "checkpoints": {"best": {"step": best}} if best else {},
        **more,
    }


def look(seen, now=0.0, **kwargs):
    return watch.events(view(**kwargs), seen, now, 500, 360)


def test_each_event_is_told_once():
    seen = {}
    assert watch.events({"status": "queued", "attempts": []}, seen, 0, 500, 360) == [
        "status queued"
    ]
    assert look(seen, stage="dry") == ["status running dry"]
    assert look(seen, step=10) == ["status running train"]
    assert look(seen, step=499) == []
    assert look(seen, step=510, best=500) == [
        "step 510 of 2000, 2.00 steps/s",
        "new best checkpoint at step 500",
    ]
    assert look(seen, step=520, best=500) == []
    failed = look(seen, status="held", step=520, best=500, error={"message": "boom\n  here"})
    assert failed == ["status held train: boom here"]


def test_a_stall_is_told_once_and_again_after_progress():
    seen = {}
    look(seen, now=0, step=5)
    assert look(seen, now=300, step=5) == []
    assert look(seen, now=361, step=5) == ["STALL: no new step for 6 min (at step 5)"]
    assert look(seen, now=900, step=5) == []
    assert look(seen, now=960, step=6) == []
    assert len(look(seen, now=1400, step=6)) == 1


def test_a_failed_shard_is_told():
    seen = {}
    shards = [{"job": "DY-1/2.0", "status": "running"}, {"job": "DY-1/2.1", "status": "running"}]
    look(seen, shards=shards)
    shards = [shards[0], {"job": "DY-1/2.1", "status": "failed"}]
    assert look(seen, shards=shards) == ["shard DY-1/2.1 failed"]


def test_it_reads_the_file_again_survives_errors_and_ends(monkeypatch, tmp_path, capsys):
    listed = tmp_path / "jobs.txt"
    listed.write_text("DY-1/1")
    answers = [watch.ApiError("Airon answered 502"), view(), view(status="done"), view("done")]
    asked = []

    def call(method, path):
        asked.append(path)
        answer = answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer

    def sleep(_):
        if len(asked) == 2:
            listed.write_text("DY-1/1 DY-2/1")

    monkeypatch.setattr(watch, "call", call)
    monkeypatch.setattr(watch.time, "sleep", sleep)
    assert watch.main(["--file", str(listed)]) == 0
    out = capsys.readouterr().out
    assert "watch error: Airon answered 502" in out and "DY-2/1 status done" in out
    assert out.strip().endswith("the watch ends")
    assert asked[-1] == "/v1/jobs/DY-2/1/status"


def test_it_wants_jobs():
    with pytest.raises(SystemExit):
        watch.main([])
