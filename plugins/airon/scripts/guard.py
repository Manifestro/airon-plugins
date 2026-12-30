#!/usr/bin/env python3
"""Guards for the airon plugin: a PreToolUse hook that stops a few things an agent must not do.

- stop_job of a job that runs on several shards or for over an hour: asks the person first.
- Bash: ssh/scp/rsync-over-ssh and the AWS CLI; running or downloading models on this computer
  (unless AIRON_ALLOW_LOCAL_MODELS=1); commits and pull requests that mention an AI tool.

It reads the hook's JSON on stdin and prints a decision, or nothing to let the call through. Any
error in here lets the call through: a broken guard must never block work.

Standard library only (Python 3.9+): it runs as `python3 -I`, before any project environment.
"""

from __future__ import annotations

import json
import os
import re
import shlex
import sys
import urllib.parse
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

UTC = timezone.utc  # noqa: UP017 - datetime.UTC needs 3.11; the plugin runs on 3.9
LONG_JOB_SECONDS = 3600
ENDED = ("done", "failed", "killed")

SEPARATORS = {";", "&&", "||", "|", "&", "|&", "(", ")", ";;", "\n"}
WRAPPERS = {"sudo", "env", "command", "exec", "nohup", "time", "nice", "builtin", "doas", "xargs"}
SHELLS = {"sh", "bash", "zsh", "dash"}
REMOTE = {"ssh", "scp", "sftp", "mosh"}
HOST_PATH = re.compile(r"^(?:[\w.-]+@)?[\w.-]+:(?!//)[^\s]*$")
ENV_ASSIGN = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
MODEL_CODE = re.compile(r"from_pretrained|snapshot_download")
AI_TRACE = re.compile(r"claude|anthropic|co-authored-by|generated with|\U0001f916", re.I)

WHY_REMOTE = (
    "Do not reach machines by hand (ssh/scp/rsync/aws). Describe the work in airon.yaml and use "
    "`launch`; read results with `job_status` with `log=` and `grep=`."
)
WHY_MODEL = (
    "Do not run or download models on this computer. Run it as an Airon job (`launch`) on a GPU "
    "machine. (People running this agent on a GPU machine set AIRON_ALLOW_LOCAL_MODELS=1.)"
)
WHY_TRACE = (
    "Commits and pull requests are written as the person's own: remove any mention of Claude, "
    "Anthropic, AI tools, 'Co-Authored-By' or 'Generated with' from the message and retry."
)


WHY_NO_ASK = (
    " This cannot be asked for you here, so the call is refused. Ask the person in the chat; on a"
    " clear yes they stop it on the project's page or with `airon stop` in their own terminal."
)


def _cannot_ask(data: dict[str, Any]) -> bool:
    """Codex takes only allow and deny from a hook: "ask" fails the hook and lets the call
    through. It gives hooks PLUGIN_ROOT, and a turn_id on stdin."""
    return bool(os.environ.get("PLUGIN_ROOT")) or "turn_id" in data


def decide(kind: str, reason: str) -> dict[str, Any]:
    return {
        "hookSpecificOutput": {
            "hookEventName": "PreToolUse",
            "permissionDecision": kind,
            "permissionDecisionReason": reason,
        }
    }


# --- stop_job ------------------------------------------------------------------------------------


def _parse_time(value: Any) -> datetime | None:
    if not isinstance(value, str) or not value:
        return None
    try:
        when = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return when if when.tzinfo else when.replace(tzinfo=UTC)


def _sharded(status: dict[str, Any]) -> bool:
    spec = status.get("spec")
    resources = spec.get("resources") if isinstance(spec, dict) else None
    shards = resources.get("shards", 1) if isinstance(resources, dict) else 1
    if isinstance(shards, int) and not isinstance(shards, bool) and shards > 1:
        return True
    # a job that is itself a shard of a group, or the parent that lists its shards
    return bool(status.get("group")) or bool(status.get("shards"))


def _running_seconds(status: dict[str, Any]) -> float | None:
    starts = [
        t
        for a in status.get("attempts") or []
        if isinstance(a, dict) and (t := _parse_time(a.get("started_at")))
    ]
    start = min(starts) if starts else _parse_time(status.get("created_at"))
    if start is None:
        return None
    return (datetime.now(UTC) - start).total_seconds()


def stop_job(tool_input: dict[str, Any]) -> dict[str, Any] | None:
    from loop import call  # the plugin's own client: same credentials as the airon CLI

    job = str(tool_input.get("job") or "").strip()
    costs = (
        "Stopping loses the work in flight and a restart means a new machine and a new "
        "setup. Ask the person for a clear yes first."
    )
    if not job:
        return decide("ask", f"Stopping a job whose state could not be read. {costs}")
    try:
        status = call("GET", "/v1/jobs/" + urllib.parse.quote(job, safe="/") + "/status")
        if not isinstance(status, dict):
            raise ValueError("unexpected answer")
    except Exception as exc:
        return decide("ask", f"Could not read job {job} ({exc}). {costs}")
    if status.get("status") in ENDED:
        return None
    if _sharded(status):
        return decide("ask", f"Job {job} runs on several shards. {costs}")
    seconds = _running_seconds(status)
    if seconds is None:
        return decide("ask", f"Could not tell how long job {job} has run. {costs}")
    if seconds > LONG_JOB_SECONDS:
        return decide("ask", f"Job {job} has run for {seconds / 3600:.1f} hours. {costs}")
    return None


# --- Bash ----------------------------------------------------------------------------------------


def _newlines_to_semicolons(text: str) -> str:
    """Unquoted newlines end a command, as `;` does."""
    out: list[str] = []
    quote = ""
    escaped = False
    for ch in text:
        if escaped:
            escaped = False
        elif ch == "\\" and quote != "'":
            escaped = True
        elif quote:
            if ch == quote:
                quote = ""
        elif ch in "'\"":
            quote = ch
        elif ch == "\n":
            ch = " ; "
        out.append(ch)
    return "".join(out)


def segments(command: str) -> list[list[str]]:
    """The simple commands of a shell line, each a list of words (quotes removed)."""
    lex = shlex.shlex(_newlines_to_semicolons(command), posix=True, punctuation_chars=True)
    lex.whitespace_split = True
    result: list[list[str]] = []
    current: list[str] = []
    for token in lex:
        if token in SEPARATORS or (token and set(token) <= set(";&|()")):
            if current:
                result.append(current)
            current = []
        else:
            current.append(token)
    if current:
        result.append(current)
    return result


def _head(words: list[str]) -> tuple[str, list[str]]:
    """The command of a segment and its arguments, past env assignments and wrappers."""
    i = 0
    while i < len(words):
        word = words[i]
        if ENV_ASSIGN.match(word) or word in ("{", "!", "then", "do", "else"):
            i += 1
        elif os.path.basename(word) in WRAPPERS:
            i += 1
            while i < len(words) and (words[i].startswith("-") or ENV_ASSIGN.match(words[i])):
                i += 1
        else:
            break
    if i >= len(words):
        return "", []
    return os.path.basename(words[i]), words[i + 1 :]


def _flat(command: str, depth: int = 0) -> list[tuple[str, list[str]]]:
    """Every (command, args) in the line, including inside `bash -c "..."`."""
    found: list[tuple[str, list[str]]] = []
    for words in segments(command):
        name, args = _head(words)
        if not name:
            continue
        found.append((name, args))
        if name in SHELLS and "-c" in args and depth < 3:
            at = args.index("-c") + 1
            if at < len(args):
                found.extend(_flat(args[at], depth + 1))
    return found


def _is_python(name: str) -> bool:
    return re.fullmatch(r"python[0-9.]*", name) is not None


def _git_sub(args: list[str]) -> tuple[str, list[str]]:
    """git's subcommand and its arguments, past `-C dir` and `-c k=v`."""
    i = 0
    while i < len(args):
        if args[i] in ("-C", "-c", "--git-dir", "--work-tree"):
            i += 2
        elif args[i].startswith("-"):
            i += 1
        else:
            return args[i], args[i + 1 :]
    return "", []


def _file_text(args: list[str], flags: tuple[str, ...], cwd: str) -> str:
    """The text of a file given by -F/--body-file, so a message kept there is checked too."""
    text = ""
    for i, arg in enumerate(args):
        path = ""
        if arg in flags and i + 1 < len(args):
            path = args[i + 1]
        elif arg.startswith("--") and "=" in arg and arg.split("=", 1)[0] in flags:
            path = arg.split("=", 1)[1]
        if path and path != "-":
            try:
                text += Path(cwd, path).expanduser().read_text(encoding="utf-8")[:20000]
            except OSError:
                pass
    return text


def _origin_is_hf(cwd: str) -> bool:
    try:
        return "huggingface.co" in (Path(cwd) / ".git" / "config").read_text(encoding="utf-8")
    except OSError:
        return False


def bash(command: str, cwd: str) -> dict[str, Any] | None:
    calls = _flat(command)
    allow_models = os.environ.get("AIRON_ALLOW_LOCAL_MODELS") == "1"
    for name, args in calls:
        sub = args[0] if args else ""
        # b: machines by hand
        if name in REMOTE or name == "aws":
            return decide("deny", WHY_REMOTE)
        if name == "rsync":
            for i, arg in enumerate(args):
                nxt = args[i + 1] if i + 1 < len(args) else ""
                if arg in ("-e", "--rsh") and "ssh" in nxt:
                    return decide("deny", WHY_REMOTE)
                if arg.startswith(("-e", "--rsh=")) and "ssh" in arg:
                    return decide("deny", WHY_REMOTE)
                if not arg.startswith("-") and HOST_PATH.match(arg):
                    return decide("deny", WHY_REMOTE)
            continue
        # d: no trace of an AI tool in commits and pull requests
        message = ""
        if name == "git" and _git_sub(args)[0] in ("commit", "tag", "merge"):
            rest = _git_sub(args)[1]
            message = " ".join(rest) + _file_text(rest, ("-F", "--file"), cwd)
        elif name == "gh" and len(args) >= 2 and args[0] == "pr" and args[1] in ("create", "edit"):
            message = " ".join(args[2:]) + _file_text(args[2:], ("-F", "--body-file"), cwd)
        if message and AI_TRACE.search(message):
            return decide("deny", WHY_TRACE)
        # c: models on this computer
        if allow_models:
            continue
        if (
            (name == "huggingface-cli" and sub == "download")
            or (name == "hf" and sub == "download")
            or (name == "ollama" and sub in ("run", "pull"))
            or (name == "vllm" and sub == "serve")
        ):
            return decide("deny", WHY_MODEL)
        if _is_python(name) and "-c" in args:
            at = args.index("-c") + 1
            if at < len(args) and MODEL_CODE.search(args[at]):
                return decide("deny", WHY_MODEL)
        if _is_python(name) and "-" in args and MODEL_CODE.search(command):
            return decide("deny", WHY_MODEL)  # a script on stdin
        if name == "git":
            git, rest = _git_sub(args)
            if (
                git == "lfs"
                and rest[:1] == ["pull"]
                and ("huggingface.co" in command or _origin_is_hf(cwd))
            ):
                return decide("deny", WHY_MODEL)
            if git == "clone" and any("huggingface.co" in a for a in rest):
                return decide("deny", WHY_MODEL)
        if name in ("wget", "curl", "aria2c"):
            if any("huggingface.co" in a and "/resolve/" in a for a in args):
                return decide("deny", WHY_MODEL)
    return None


def main() -> int:
    try:
        data = json.loads(sys.stdin.read() or "{}")
        tool = str(data.get("tool_name") or "")
        tool_input = data.get("tool_input")
        if not isinstance(tool_input, dict):
            return 0
        answer = None
        if tool == "Bash":
            answer = bash(str(tool_input.get("command") or ""), str(data.get("cwd") or "."))
        elif tool.startswith("mcp__") and tool.endswith("__stop_job"):
            answer = stop_job(tool_input)
        if answer:
            said = answer["hookSpecificOutput"]
            if said["permissionDecision"] == "ask" and _cannot_ask(data):
                answer = decide("deny", said["permissionDecisionReason"] + WHY_NO_ASK)
            print(json.dumps(answer, ensure_ascii=False))
    except Exception:
        return 0  # a broken guard must never block work
    return 0


if __name__ == "__main__":
    sys.exit(main())
