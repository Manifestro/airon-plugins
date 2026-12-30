"""The airon plugin's PreToolUse guards (plugins/airon/scripts/guard.py), run as the hook runs."""

from __future__ import annotations

import json
import subprocess
import sys
import threading
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from typing import Any

import pytest

GUARD = Path(__file__).resolve().parent.parent / "plugins" / "airon" / "scripts" / "guard.py"


def run(payload: dict[str, Any], env: dict[str, str] | None = None, raw: str | None = None):
    base = {"PATH": "/usr/bin:/bin", "HOME": "/nonexistent", "AIRON_DIR": "/nonexistent"}
    done = subprocess.run(
        [sys.executable, "-I", str(GUARD)],
        input=raw if raw is not None else json.dumps(payload),
        capture_output=True,
        text=True,
        env={**base, **(env or {})},
        timeout=30,
    )
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)["hookSpecificOutput"] if done.stdout.strip() else None


def bash(command: str, env: dict[str, str] | None = None, cwd: str = "/tmp"):
    return run({"tool_name": "Bash", "tool_input": {"command": command}, "cwd": cwd}, env)


# --- machines by hand -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "ssh host ls",
        "scp a.txt host:/tmp/",
        "cd x && ssh -i key host",
        "ls | ssh host cat",
        "echo hi; aws s3 ls",
        "aws ec2 describe-instances",
        "sudo aws s3 ls",
        "AWS_PROFILE=x aws s3 ls",
        "/usr/local/bin/aws s3 ls",
        "rsync -avz -e ssh ./out host:/data",
        "rsync -av ./out user@host:/data",
        "rsync -av --rsh=ssh ./out /data",
        "bash -c 'ssh host ls'",
        "true\nssh host",
        "(ssh host ls)",
    ],
)
def test_machines_denied(command):
    got = bash(command)
    assert got and got["permissionDecision"] == "deny"
    assert got["hookEventName"] == "PreToolUse"
    assert "launch" in got["permissionDecisionReason"]


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "fix ssh docs"',
        "echo ssh",
        "grep -r aws src/",
        "man ssh",
        "cat awsome.txt",
        "rsync -av ./a ./b",
        "rsync -av ./a /tmp/b",
        "ls",
        "pip install awscli",
        "export AWS_REGION=eu-north-1",
        "curl https://example.com/x",
    ],
)
def test_machines_allowed(command):
    assert bash(command) is None


# --- models on this computer ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        "huggingface-cli download org/model",
        "hf download org/model",
        "ollama run llama3",
        "ollama pull llama3",
        "vllm serve org/model",
        "python -c 'from transformers import AutoModel; AutoModel.from_pretrained(\"x\")'",
        "python3 -c \"from huggingface_hub import snapshot_download; snapshot_download('x')\"",
        "python3 - <<'EOF'\nfrom_pretrained('x')\nEOF",
        "wget https://huggingface.co/org/model/resolve/main/w.safetensors",
        "curl -L https://huggingface.co/org/model/resolve/main/w.bin -o w.bin",
        "git lfs pull https://huggingface.co/org/m",
        "git clone https://huggingface.co/org/model",
        "cd m && HF_TOKEN=x huggingface-cli download org/model",
    ],
)
def test_models_denied(command):
    got = bash(command)
    assert got and got["permissionDecision"] == "deny"
    assert "Airon job" in got["permissionDecisionReason"]


def test_models_allowed_with_escape_hatch():
    env = {"AIRON_ALLOW_LOCAL_MODELS": "1"}
    assert bash("huggingface-cli download org/model", env) is None
    assert bash("ollama run llama3", env) is None
    assert bash("vllm serve org/model", env) is None
    # the hatch opens only the model rule
    assert bash("ssh host", env)["permissionDecision"] == "deny"
    assert bash("AIRON_ALLOW_LOCAL_MODELS=0 hf download x") is not None


@pytest.mark.parametrize(
    "command",
    [
        "python -c 'print(1)'",
        "python train.py",
        "echo huggingface-cli download",
        'git commit -m "document hf download"',
        "curl https://huggingface.co/api/models/org/model",
        "curl https://huggingface.co/org/model/blob/main/README.md",
        "ollama list",
        "vllm --version",
        "git lfs pull",
        "git clone https://github.com/org/repo",
        "cat from_pretrained.txt",
    ],
)
def test_models_allowed(command, tmp_path):
    assert bash(command, cwd=str(tmp_path)) is None


def test_lfs_pull_in_a_hugging_face_clone(tmp_path):
    (tmp_path / ".git").mkdir()
    (tmp_path / ".git" / "config").write_text(
        '[remote "origin"]\n url = https://huggingface.co/o/m\n'
    )
    assert bash("git lfs pull", cwd=str(tmp_path))["permissionDecision"] == "deny"


# --- no AI trace in git ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "Add loop\n\nCo-Authored-By: Claude <x@y.z>"',
        'git commit -m "fix" -m "Generated with a tool"',
        'git commit -am "ask Anthropic docs"',
        "git commit -m 'CLAUDE notes'",
        'git commit -m "robot \U0001f916"',
        'git add . && git commit -m "co-authored-by: bot"',
        'git -C repo commit -m "Claude fix"',
        "git commit -m \"$(cat <<'EOF'\nfix\n\nGenerated with Claude Code\nEOF\n)\"",
        'gh pr create --title "x" --body "Generated with Claude Code"',
        'gh pr create --title "Claude plugin" --body ok',
        'gh pr edit 3 --body "by Anthropic"',
    ],
)
def test_trace_denied(command):
    got = bash(command)
    assert got and got["permissionDecision"] == "deny"
    assert "person's own" in got["permissionDecisionReason"]


def test_trace_in_message_file(tmp_path):
    (tmp_path / "msg.txt").write_text("fix\n\nCo-Authored-By: Claude\n")
    got = bash("git commit -F msg.txt", cwd=str(tmp_path))
    assert got and got["permissionDecision"] == "deny"


@pytest.mark.parametrize(
    "command",
    [
        'git commit -m "Add the loop guard"',
        "git commit --amend --no-edit",
        'git commit -m "fix ssh docs"',
        'gh pr create --title "Add guards" --body "Stops long jobs"',
        "gh pr view 3 --comments",
        "git log --grep Claude",
        'echo "Claude" > notes.txt',
        "git push origin main",
        "git status && git diff",
    ],
)
def test_trace_allowed(command):
    assert bash(command) is None


def test_message_file_clean(tmp_path):
    (tmp_path / "msg.txt").write_text("fix the loop\n")
    assert bash("git commit -F msg.txt", cwd=str(tmp_path)) is None


# --- stop_job -------------------------------------------------------------------------------------


def ago(**kw):
    return (datetime.now(UTC) - timedelta(**kw)).isoformat()


@pytest.fixture
def server():
    answers: dict[str, Any] = {}
    seen: list[str] = []

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            seen.append(self.path + "|" + str(self.headers.get("Authorization")))
            job = self.path.split("/v1/jobs/", 1)[1].rsplit("/status", 1)[0]
            body = answers.get(job)
            self.send_response(200 if body is not None else 404)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps(body if body is not None else {"detail": "no"}).encode())

        def log_message(self, *args):
            pass

    httpd = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    env = {"AIRON_URL": f"http://127.0.0.1:{httpd.server_port}", "AIRON_API_KEY": "test-key"}
    yield answers, env, seen
    httpd.shutdown()


def stop(job: str, env: dict[str, str], tool: str = "mcp__airon__stop_job"):
    return run({"tool_name": tool, "tool_input": {"session_id": "s", "job": job}}, env)


def job(shards: int = 1, started: str | None = None, status: str = "running", **extra):
    return {
        "job": "DY-1",
        "status": status,
        "created_at": started,
        "spec": {"resources": {"shards": shards}},
        "attempts": [{"attempt": 1, "started_at": started}],
        **extra,
    }


def test_stop_short_single_machine_job_passes(server):
    answers, env, seen = server
    answers["DY-1"] = job(started=ago(minutes=10))
    assert stop("DY-1", env) is None
    assert seen[0].startswith("/v1/jobs/DY-1/status|Bearer test-key")


def test_stop_job_with_a_slash_in_its_name(server):
    answers, env, seen = server
    answers["DY-40/2"] = job(started=ago(minutes=5))
    assert stop("DY-40/2", env) is None
    assert seen[0].startswith("/v1/jobs/DY-40/2/status")


def test_stop_sharded_job_asks(server):
    answers, env, _ = server
    answers["DY-1"] = job(shards=4, started=ago(minutes=1))
    got = stop("DY-1", env)
    assert got["permissionDecision"] == "ask"
    assert "shards" in got["permissionDecisionReason"]
    assert "work in flight" in got["permissionDecisionReason"]


def test_a_host_that_cannot_ask_refuses(server):
    """Codex lets a call through when a hook answers "ask", so there it is a refusal."""
    answers, env, _ = server
    answers["DY-1"] = job(shards=4, started=ago(minutes=1))
    call = {"tool_name": "mcp__airon__stop_job", "tool_input": {"job": "DY-1"}}
    for got in (run(call | {"turn_id": "t"}, env), run(call, env | {"PLUGIN_ROOT": "/x"})):
        assert got["permissionDecision"] == "deny"
        assert "Ask the person in the chat" in got["permissionDecisionReason"]
    answers["DY-2"] = job(started=ago(minutes=1))
    assert run({**call, "tool_input": {"job": "DY-2"}, "turn_id": "t"}, env) is None


def test_stop_a_shard_asks(server):
    answers, env, _ = server
    answers["DY-1/2"] = job(started=ago(minutes=1), shard=2, group={"job": "DY-1", "shards": []})
    assert stop("DY-1/2", env)["permissionDecision"] == "ask"


def test_stop_long_job_asks(server):
    answers, env, _ = server
    answers["DY-1"] = job(started=ago(hours=2))
    got = stop("DY-1", env)
    assert got["permissionDecision"] == "ask"
    assert "restart" in got["permissionDecisionReason"]


def test_stop_uses_first_attempt_not_latest(server):
    answers, env, _ = server
    body = job(started=ago(minutes=5))
    body["attempts"] = [
        {"attempt": 1, "started_at": ago(hours=3)},
        {"attempt": 2, "started_at": ago(minutes=5)},
    ]
    answers["DY-1"] = body
    assert stop("DY-1", env)["permissionDecision"] == "ask"


def test_stop_ended_job_passes(server):
    answers, env, _ = server
    answers["DY-1"] = job(shards=4, started=ago(hours=9), status="done")
    assert stop("DY-1", env) is None


def test_stop_unreadable_job_asks(server):
    _, env, _ = server
    got = stop("DY-404", env)
    assert got["permissionDecision"] == "ask"
    assert "Could not read" in got["permissionDecisionReason"]


def test_stop_without_credentials_asks():
    got = stop("DY-1", {})
    assert got["permissionDecision"] == "ask"


def test_stop_unreachable_server_asks():
    env = {"AIRON_URL": "http://127.0.0.1:9", "AIRON_API_KEY": "k"}
    assert stop("DY-1", env)["permissionDecision"] == "ask"


@pytest.mark.parametrize(
    "tool",
    ["mcp__plugin_airon_airon__stop_job", "mcp__3f2c1a9e-aaaa-bbbb-cccc-0123456789ab__stop_job"],
)
def test_stop_tool_name_variants(server, tool):
    answers, env, _ = server
    answers["DY-1"] = job(shards=2, started=ago(minutes=1))
    assert stop("DY-1", env, tool)["permissionDecision"] == "ask"


def test_other_tools_pass(server):
    _, env, seen = server
    for tool in ("mcp__airon__job_status", "mcp__airon__stop_job_later", "Read", "Edit"):
        assert run({"tool_name": tool, "tool_input": {"job": "DY-1"}}, env) is None
    assert seen == []


# --- never blocks by accident ---------------------------------------------------------------------


@pytest.mark.parametrize("raw", ["", "not json", "[]", "null", '{"tool_name": "Bash"}'])
def test_garbage_input_passes(raw):
    assert run({}, raw=raw) is None


def test_unbalanced_quotes_pass():
    assert bash("echo 'unclosed ssh") is None


def test_hooks_json_wires_the_guard():
    hooks = json.loads((GUARD.parent.parent / "hooks" / "hooks.json").read_text())["hooks"]
    assert "Stop" in hooks
    matchers = {m["matcher"] for m in hooks["PreToolUse"]}
    assert matchers == {"Bash", "mcp__.*__stop_job"}
