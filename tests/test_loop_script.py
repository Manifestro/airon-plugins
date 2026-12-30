"""The loop script's start arguments and the step it renders."""

from __future__ import annotations

import importlib.util
import io
import json
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "airon" / "scripts" / "loop.py"
spec = importlib.util.spec_from_file_location("loop", SCRIPT)
loop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loop)

BASE = {
    "project": "dy",
    "turn": 2,
    "goal": "Prepare data",
    "max_experiments": 10,
    "budget_floor_usd": 20.0,
}


def test_a_goal_in_words_asks_the_agent_to_say_done():
    text = loop.render({**BASE, "metric": None, "done_when": "all in the catalogue"}, ["x"])
    assert "Done when: all in the catalogue" in text
    assert "<airon-loop>done:" in text and "{" not in text.split("Where things")[0]


def test_a_metric_goal_is_judged_by_the_server():
    text = loop.render({**BASE, "metric": "eval/wer", "direction": "min", "target": 0.1}, [])
    assert "Judged by `eval/wer` (lower is better, target 0.1)" in text
    assert "<airon-loop>done:" not in text


def test_start_wants_all_three_metric_flags_or_none(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    sent = []
    monkeypatch.setattr(loop, "call", lambda m, p, b: sent.append(b) or {"id": "L1", **BASE})
    with pytest.raises(SystemExit):
        loop.start(["x", "--project", "dy", "--metric", "eval/wer"])
    assert loop.start(["Prepare", "data", "--project", "dy", "--done", "all in"]) == 0
    assert sent[-1]["done_when"] == "all in" and "metric" not in sent[-1]
    (tmp_path / ".claude" / "airon-loop.local.json").unlink()
    args = ["x", "--project", "dy", "--metric", "eval/wer", "--goal", "min", "--target", "0.1"]
    assert loop.start(args) == 0
    assert (sent[-1]["metric"], sent[-1]["direction"]) == ("eval/wer", "min")
    assert sent[-1]["target"] == 0.1


def test_requests_carry_the_plugin_agent_name(monkeypatch):
    seen = {}

    class Answer:
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def read(self):
            return b"{}"

    def fake(request, timeout):
        seen["agent"] = request.get_header("User-agent")
        return Answer()

    monkeypatch.setenv("AIRON_URL", "https://example.test")
    monkeypatch.setenv("AIRON_API_KEY", "k")
    monkeypatch.setattr(loop.urllib.request, "urlopen", fake)
    loop.call("GET", "/api/loops/x")
    assert seen["agent"].startswith("airon-plugin/")


def answers(monkeypatch, replies):
    """Fake Airon: each GET /watch gets the next reply (an exception is raised)."""
    seen = []

    def fake(method, path, body=None):
        seen.append(path)
        reply = replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply

    monkeypatch.setattr(loop, "call", fake)
    monkeypatch.setattr(loop, "POLL_SECONDS", 0.0)
    monkeypatch.setattr(loop.time, "sleep", lambda s: None)
    return seen


def test_wait_wakes_when_the_fingerprint_moves(monkeypatch):
    seen = answers(
        monkeypatch,
        [{"status": "running", "fingerprint": "a"}] * 3
        + [{"status": "running", "fingerprint": "b"}],
    )
    woke = loop.wait("L1", "a")
    assert "something changed" in woke["note"] and len(seen) == 4
    assert seen[0] == "/api/loops/L1/watch?since=a"
    assert "before you waited" in woke["note"]  # an older Airon sends no fresh lines


def test_a_wake_carries_the_lines_as_they_are_now(monkeypatch):
    fresh = ["CS-53: its job CS-53/1 has ended (done): read its result and close CS-53"]
    answers(monkeypatch, [{"status": "running", "fingerprint": "b", "lines": fresh}])
    woke = loop.wait("L1", "a")
    assert woke["lines"] == fresh and "as of now" in woke["note"]


def test_wait_ends_when_a_person_stops_the_loop(monkeypatch):
    answers(monkeypatch, [{"status": "stopped", "end_reason": "enough", "fingerprint": "a"}])
    assert loop.wait("L1", "a") == {"ended": "enough"}


def test_wait_gives_up_after_its_time_and_says_to_wait_again(monkeypatch):
    answers(monkeypatch, [{"status": "running", "fingerprint": "a"}] * 5)
    clock = iter(range(0, 10_000, 60))
    monkeypatch.setattr(loop.time, "monotonic", lambda: next(clock))
    monkeypatch.setattr(loop, "WAIT_SECONDS", 200.0)
    woke = loop.wait("L1", "a")
    assert "nothing changed" in woke["note"] and "<airon-loop>waiting" in woke["note"]


def test_wait_survives_a_few_failures_and_ends_on_a_lost_key(monkeypatch):
    blip = loop.ApiError("down")
    answers(monkeypatch, [blip, blip, {"status": "running", "fingerprint": "b"}])
    assert "something changed" in loop.wait("L1", "a")["note"]
    answers(monkeypatch, [loop.ApiError("Airon answered 401: no", 401)])
    assert loop.wait("L1", "a") == {"ended": "Airon answered 401: no"}


def test_resume_takes_over_the_folders_loop(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.delenv("CODEX_THREAD_ID", raising=False)
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "new")
    loop.save(loop.state_path(), {"loop_id": "L1", "session_id": "old", "loop": {}})
    monkeypatch.setattr(
        loop, "call", lambda m, p, b=None: {"id": "L1", "status": "running", **BASE}
    )
    assert loop.resume([]) == 0
    assert loop.load(loop.state_path())["session_id"] == "new"
    assert "resumed in a new session" in capsys.readouterr().out


def test_resume_refuses_an_ended_loop_and_needs_an_id(monkeypatch, tmp_path, capsys):
    monkeypatch.chdir(tmp_path)
    assert loop.resume([]) == 1
    monkeypatch.setattr(loop, "call", lambda m, p, b=None: {"id": "L2", "status": "over"})
    assert loop.resume(["L2"]) == 1 and loop.load(loop.state_path()) is None


def test_wait_on_a_server_without_watch_wakes_and_ends_nothing(monkeypatch):
    answers(monkeypatch, [loop.ApiError("Airon answered 404: Not Found", 404)])
    assert "cannot wait" in loop.wait("L1", "a")["note"]


def test_a_loop_with_no_job_going_waits_briefly_and_says_why(monkeypatch):
    assert loop.in_flight({"last_status": {"jobs": [{"job": "CS-55/1", "status": "running"}]}})
    assert loop.in_flight({"last_status": {"jobs": [{"job": "CS-55/1", "status": "approval"}]}})
    assert not loop.in_flight({"last_status": {"jobs": [{"job": "CS-54/2", "status": "done"}]}})
    assert not loop.in_flight({"last_status": {"jobs": []}})
    answers(monkeypatch, [{"status": "running", "fingerprint": "a"}] * 20)
    clock = iter(range(0, 10_000, 60))
    monkeypatch.setattr(loop.time, "monotonic", lambda: next(clock))
    woke = loop.wait("L1", "a", 600.0)
    assert "no job is going in Airon" in woke["note"] and "in this turn" in woke["note"]


def test_codex_names_its_own_session_and_gives_the_last_message(monkeypatch, tmp_path, capsys):
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "outer")  # started from another session
    monkeypatch.setenv("CODEX_THREAD_ID", "thread")
    assert loop.session_id() == "thread"
    loop.save(loop.state_path(str(tmp_path)), {"loop_id": "L1", "session_id": "thread"})
    sent = []
    monkeypatch.setattr(
        loop, "call", lambda m, p, b: sent.append(b) or {"action": "continue", "loop": dict(BASE)}
    )
    given = {
        "cwd": str(tmp_path),
        "session_id": "thread",
        "transcript_path": None,
        "last_assistant_message": "ok <airon-loop>done: all</airon-loop>",
    }
    monkeypatch.setattr("sys.stdin", io.StringIO(json.dumps(given)))
    assert loop.hook() == 0
    assert sent == [{"said": "done: all"}]
    assert json.loads(capsys.readouterr().out)["decision"] == "block"


def test_every_manifest_names_one_version():
    root = SCRIPT.parent.parent
    market = json.loads((root.parent.parent / ".claude-plugin" / "marketplace.json").read_text())
    versions = {
        json.loads((root / d / "plugin.json").read_text())["version"]
        for d in (".claude-plugin", ".codex-plugin")
    }
    assert versions == {loop.VERSION, market["plugins"][0]["version"]}
