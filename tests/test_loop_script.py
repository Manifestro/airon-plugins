"""The loop script's start arguments and the step it renders."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "plugins" / "airon" / "scripts" / "loop.py"
spec = importlib.util.spec_from_file_location("loop", SCRIPT)
loop = importlib.util.module_from_spec(spec)
spec.loader.exec_module(loop)

BASE = {"project": "dy", "turn": 2, "goal": "Prepare data", "max_experiments": 10,
        "budget_floor_usd": 20.0}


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
    assert (sent[-1]["metric"], sent[-1]["direction"], sent[-1]["target"]) == ("eval/wer", "min", 0.1)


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
