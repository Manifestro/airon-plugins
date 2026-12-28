---
name: airon-cli
description: Use when you must start, follow, retry or stop an Airon experiment's job from the terminal with the `airon` command, set up the `airon` CLI on a machine, or upload runs that were saved offline. Triggers are "run it on Airon", "launch with the CLI", "airon launch", "airon run", "airon status", "airon retry", "airon stop", "airon login", "airon sync", "runs did not upload", "sync the runs".
---

# Running experiments on Airon with the `airon` CLI

The `airon` command (PyPI package `airon`) starts and follows jobs. The experiment itself (its
record in the tree, hypothesis, verdict) is made with the MCP tools: the CLI runs code for an
experiment that already exists and is `running`.

## 0. Once per machine

```bash
pip install airon            # or: uv tool install airon
airon login --url <server>   # asks for the API key: a developer key (a tracker key cannot launch)
airon doctor                 # checks the address and key, writes a test run, lists unsynced runs
```

`AIRON_URL` and `AIRON_API_KEY` in the environment win over what `airon login` saved. The address
has no `/v1`. Exit codes of every command: 0 ok, 1 a check or upload failed, 2 wrong usage or
nothing configured.

## 1. The experiment (MCP, not the CLI)

1. `connect` → `tree` → `create_experiment(title, parent, changes, hypothesis)`.
2. Write gates and outcome → action into it with `update(section=...)` before anything runs.

## 2. The file

```bash
airon init --experiment DY-40              # a training job
airon init --experiment DY-44 --type run   # a job that does not train: download, process, prepare data
```

It writes `airon.yaml` at the repository root with explanations. Fix every line marked `CHECK`
(skill `airon-yaml` has every key). `--force` replaces an existing file.

```bash
airon check            # validate with the server for a launch; free, runs nothing; shows estimate_usd
airon check --local    # validate for `airon run` on this machine
```

Repeat until it says ready. Read the warnings.

## 3. Commit, push, mark running

```bash
git add -A && git commit -m "DY-40: <what it changes>" && git push
git rev-parse HEAD
```

Then `update_experiment(session_id, doc_id, base_version, status="running", commit="<sha>")`
(the experiment's document id and current version, from `read` or `create_experiment`). A job runs only
for a `running` experiment, and the machine clones the pushed commit: uncommitted changes stay on
your computer and do not run.

## 4. Start the job

| Command | Where it runs | When |
|---|---|---|
| `airon launch` | A machine Airon rents (billable from the start). Needs a remote and a pushed commit. | Real work: training, evaluation, data jobs. The only way to get a GPU. |
| `airon run` | This machine, stage by stage, reporting to Airon. | A machine you already have (your own server). Never to run a model on a laptop. |

Both take `[file]` (default `airon.yaml`) and `--experiment DY-40` when the file names none.
`airon run --from STAGE` starts at a stage.

`airon launch` prints the job (`DY-40/1`), its machine and price, and its page. Above the project's
launch limit it waits in `approval` until a person says yes on that page: that is normal, wait.

## 5. Follow it

```bash
airon status DY-40           # the latest job of DY-40; or a job: DY-40/2
airon status DY-40 --watch   # one line per change; exits when over: 0 done, 1 failed, 130 stopped
```

Run `--watch` in the background, or use the MCP `wait_job(job, timeout_s=600)`. Never a `sleep`
loop. `queued` means no machine of the type is free yet: it starts by itself.

## 6. A failure

Read the cause (skill `airon-debug-job`) with MCP `job_status(job, stage=..., grep=..., log=...)`, or:

```bash
airon logs DY-40/1 --stage dry -n 200      # package 0.6.5 or newer
airon logs DY-40/1 --grep "error|Traceback"
```

Fix, commit, push, then:

```bash
airon retry DY-40/1                    # from the failed stage, with the pushed HEAD here
airon retry DY-40/1 --from dry         # from a given stage
airon retry DY-40/1 --same-commit      # the code the failed attempt ran (a machine problem)
airon retry DY-40/1 --file airon.yaml  # send a changed airon.yaml along
```

A `held` job keeps its machine (set up, data in place), so a retry starts in seconds. Never a new
`airon launch` instead of a retry.

## 7. Stopping

```bash
airon stop DY-40/1
```

It switches the machine off. A job on several machines, or one that has run for more than an hour:
ask the person first and say what stopping costs (the work in flight, the time to start again).

## 8. Close

`update_experiment(session_id, doc_id, base_version, status=..., metrics={...}, verdict=...,
learned="<one sentence>")`. A data job:
`result: {dataset: ...}` in `airon.yaml` registers what it made (`register_dataset` for files made
outside Airon). First compare the plan with the dataset (skill `airon-data-job`).

## Sync: runs that did not reach Airon

The SDK sends everything as it goes. What it cannot deliver (no network, server down, a crash) is
kept as JSON lines in `~/.cache/airon/runs/<run id>/` (`AIRON_DIR` moves it). A live process
uploads its backlog by itself when the server answers again. Otherwise:

```bash
airon doctor        # says how many runs are waiting
airon sync          # uploads them in order; each directory is removed once uploaded
airon sync --force  # also runs that look still alive (only when you know the process is gone)
```

`AIRON_MODE=offline` writes only to disk (a machine without internet): copy `~/.cache/airon/runs/`
to a machine with access and run `airon sync` there. Numbers that are not in Airon do not count:
sync before you close an experiment.
