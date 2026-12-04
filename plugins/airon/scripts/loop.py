#!/usr/bin/env python3
"""The agent side of an Airon research loop (docs/loops.md).

The loop lives on the Airon server: its goal, limits and whether it still runs. This script only
starts it (`start`), reports each ended turn and does what the server answers (`hook`, the Stop
hook), and stops it (`cancel`). A person may stop it or change its goal on the web; the next turn
learns it.

The agent marks a turn spent waiting with `<airon-loop>waiting</airon-loop>` and may end the loop
with `<airon-loop>stop: why</airon-loop>`; the server decides everything else.

Standard library only: it runs as a hook, before any project environment exists.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import sys
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

STATE = Path(".claude") / "airon-loop.local.json"
PROMPT = Path(__file__).resolve().parent.parent / "prompts" / "step.md"
MARK = re.compile(r"<airon-loop>(.*?)</airon-loop>", re.S)
API_FAILURES_TO_END = 3
VERSION = "0.2.1"
USER_AGENT = f"airon-plugin/{VERSION}"


class ApiError(Exception):
    def __init__(self, message: str, code: int | None = None) -> None:
        super().__init__(message)
        self.code = code


# --- Airon ---------------------------------------------------------------------------------------


def credentials() -> tuple[str, str]:
    """The same places the `airon` CLI uses: AIRON_URL and AIRON_API_KEY, else what `airon login`
    saved."""
    url = (os.environ.get("AIRON_URL") or "").strip()
    key = (os.environ.get("AIRON_API_KEY") or "").strip()
    if not (url and key):
        base = os.environ.get("AIRON_DIR")
        path = (
            Path(base).expanduser() if base else Path.home() / ".config" / "airon"
        ) / "credentials.json"
        try:
            saved = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            saved = {}
        if isinstance(saved, dict):
            url = url or str(saved.get("url") or "").strip()
            key = key or str(saved.get("api_key") or "").strip()
    if not (url and key):
        raise ApiError(
            "No Airon server or key: set AIRON_URL and AIRON_API_KEY, or run `airon login`."
        )
    url = url.rstrip("/")
    if url.endswith("/v1"):
        url = url[: -len("/v1")]
    return url, key


def call(method: str, path: str, body: dict[str, Any] | None = None) -> Any:
    url, key = credentials()
    data = json.dumps(body).encode("utf-8") if body is not None else None
    # A proxy in front of Airon may refuse Python's default agent name.
    headers = {
        "Authorization": f"Bearer {key}",
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8") or "null")
    except urllib.error.HTTPError as exc:
        try:
            detail = json.loads(exc.read().decode("utf-8")).get("detail")
        except Exception:
            detail = None
        if exc.code == 403 and "tracker" in str(detail or ""):
            detail = "a tracker key cannot run a loop; use a developer key"
        raise ApiError(f"Airon answered {exc.code}: {detail or exc.reason}", exc.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise ApiError(f"Airon could not be reached: {exc}") from None


# --- state ---------------------------------------------------------------------------------------


def state_path(cwd: str | None = None) -> Path:
    return Path(cwd or os.getcwd()) / STATE


def load(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) and data.get("loop_id") else None


def save(path: Path, state: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(f".tmp.{os.getpid()}")
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def render(loop: dict[str, Any], status: list[str]) -> str:
    """The next step, from the loop as the server holds it now: a goal changed on the web shows
    up here."""
    done_when = str(loop.get("done_when") or "").strip()
    if loop.get("metric"):
        better = "lower is better" if loop.get("direction") == "min" else "higher is better"
        judge = (
            f"Judged by `{loop.get('metric')}` ({better}, target "
            f"{float(loop.get('target') or 0):g}): the loop ends by itself when a closed "
            "experiment reaches the target."
        )
        if done_when:
            judge += f" Also asked of it: {done_when}"
    else:
        judge = (
            f"Done when: {done_when or 'the goal above is met'}. Nobody else can judge this: when"
            " it is met and recorded in Airon, end the turn with"
            " `<airon-loop>done: what is done, in one sentence</airon-loop>`. Not before, and"
            " never to escape hard work."
        )
    values = {
        "project": str(loop.get("project")),
        "turn": str(loop.get("turn")),
        "goal": str(loop.get("goal")),
        "judge": judge,
        "max_experiments": str(loop.get("max_experiments")),
        "budget_floor": f"{float(loop.get('budget_floor_usd') or 0):g}",
        "status": "\n".join(f"- {line}" for line in status) or "- (no figures this turn)",
    }
    text = PROMPT.read_text(encoding="utf-8")
    for name, value in values.items():
        text = text.replace("{" + name + "}", value)
    return text


# --- transcript ----------------------------------------------------------------------------------


def last_text(transcript: str) -> str:
    """The last text the agent wrote in its turn."""
    try:
        lines = Path(transcript).read_text(encoding="utf-8").splitlines()
    except OSError:
        return ""
    for line in reversed(lines[-400:]):
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        message = entry.get("message") if isinstance(entry, dict) else None
        if not isinstance(message, dict) or message.get("role") != "assistant":
            continue
        content = message.get("content")
        if isinstance(content, str):
            return content
        texts = [
            c.get("text", "")
            for c in content or []
            if isinstance(c, dict) and c.get("type") == "text"
        ]
        if texts:
            return texts[-1]
    return ""


# --- commands ------------------------------------------------------------------------------------


def emit(payload: dict[str, Any]) -> None:
    print(json.dumps(payload, ensure_ascii=False))


def end(path: Path, why: str) -> int:
    path.unlink(missing_ok=True)
    emit({"systemMessage": f"Airon loop over: {why}"})
    return 0


def hook() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        data = {}
    path = state_path(data.get("cwd"))
    state = load(path)
    if state is None:
        return 0  # no loop here
    if state.get("session_id") and state["session_id"] != data.get("session_id"):
        return 0  # another session's loop

    marks = MARK.findall(last_text(str(data.get("transcript_path") or "")))
    said = marks[-1].strip()[:2000] if marks else ""
    try:
        answer = call("POST", f"/api/loops/{state['loop_id']}/turn", {"said": said})
    except ApiError as exc:
        if exc.code in (401, 403, 404):
            return end(path, str(exc))
        # The server is down: go on blind for a few turns rather than drop hours of work.
        state["api_failures"] = state.get("api_failures", 0) + 1
        if state["api_failures"] >= API_FAILURES_TO_END:
            return end(path, f"Airon failed {state['api_failures']} times in a row: {exc}")
        save(path, state)
        loop = dict(state.get("loop") or {})
        status = [f"{exc} (try {state['api_failures']} of {API_FAILURES_TO_END})"]
        emit({"decision": "block", "reason": render(loop, status), "systemMessage": status[0]})
        return 0

    loop = answer.get("loop") or {}
    if answer.get("action") != "continue":
        return end(path, str(answer.get("reason") or loop.get("end_reason") or "ended"))
    state["api_failures"] = 0
    state["loop"] = loop
    save(path, state)
    status = [str(line) for line in answer.get("status") or []]
    emit(
        {
            "decision": "block",
            "reason": render(loop, status),
            "systemMessage": f"Airon loop, turn {loop.get('turn')} | " + "; ".join(status[:3]),
        }
    )
    return 0


def start(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="/airon:loop")
    parser.add_argument("goal", nargs="+", help="what the loop is after, in words")
    parser.add_argument("--project", required=True, help="the Airon project slug")
    parser.add_argument("--done", default="", help="what done means, in words")
    parser.add_argument("--metric", help="the eval/ metric that judges it, e.g. eval/wer")
    parser.add_argument("--goal", dest="direction", choices=("min", "max"))
    parser.add_argument("--target", type=float, help="value of the metric that ends the loop")
    parser.add_argument("--max-experiments", type=int, default=10)
    parser.add_argument("--budget-floor", type=float, default=20.0, help="US dollars")
    parser.add_argument("--max-turns", type=int, default=200)
    parser.add_argument("--max-wait-hours", type=float, default=24.0)
    args = parser.parse_args(argv)
    numbers = (args.metric, args.direction, args.target)
    if any(v is not None for v in numbers) and None in numbers:
        parser.error("--metric, --goal and --target go together: all three or none")

    path = state_path()
    if load(path) is not None:
        print(f"A loop is already on here ({path}). End it with /airon:cancel first.")
        return 1
    body = {
        "goal": " ".join(args.goal),
        "done_when": args.done,
        "max_experiments": args.max_experiments,
        "budget_floor_usd": args.budget_floor,
        "max_turns": args.max_turns,
        "max_wait_hours": args.max_wait_hours,
        "where": f"{socket.gethostname()}:{os.getcwd()}"[:300],
    }
    if args.metric is not None:
        body.update(metric=args.metric, direction=args.direction, target=args.target)
    try:
        loop = call("POST", f"/api/projects/{urllib.parse.quote(args.project)}/loops", body)
    except ApiError as exc:
        print(exc)
        return 1
    save(
        path,
        {
            "loop_id": loop["id"],
            "session_id": os.environ.get("CLAUDE_CODE_SESSION_ID", ""),
            "loop": loop,
        },
    )
    print(render(loop, ["the loop has just started: `connect` and `tree` show the rest"]))
    print(f"\nLoop {loop['id']}: people can follow and stop it on the project's page.")
    return 0


def cancel() -> int:
    path = state_path()
    state = load(path)
    if state is None:
        print("No Airon loop is on here.")
        return 0
    note = ""
    try:
        call("POST", f"/api/loops/{state['loop_id']}/stop", {"reason": "cancelled in the session"})
    except ApiError as exc:
        note = f" Airon was not told ({exc}); stop it on the project's page."
    path.unlink(missing_ok=True)
    print(f"Airon loop on {(state.get('loop') or {}).get('project')} stopped.{note}")
    return 0


def main() -> int:
    if len(sys.argv) < 2:
        print("usage: loop.py start ARGS | hook | cancel")
        return 2
    command, rest = sys.argv[1], sys.argv[2:]
    if command == "hook":
        try:
            return hook()
        except Exception as exc:  # a broken hook must never trap the session
            emit({"systemMessage": f"Airon loop hook failed, the loop is on hold: {exc}"})
            return 0
    if command == "start":
        return start(rest)
    if command == "cancel":
        return cancel()
    print(f"unknown command {command}")
    return 2


if __name__ == "__main__":
    sys.exit(main())
