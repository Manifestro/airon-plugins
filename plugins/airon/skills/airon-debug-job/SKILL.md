---
name: airon-debug-job
description: Use when an Airon job is held, failed, stuck, queued, waiting for approval, or you must fix and retry it. Triggers are "job failed", "job is held", "exit 137", "out of memory", "dry run failed", "retry the job", "why is my job stuck", "stop the job".
---

# Debug an Airon job

Jobs are DY-40 (a job), DY-40/2 (a shard of a split job) or DY-40/4.3 (one shard). Use the
`session_id` from `connect` in every write.

## Hard rules

- **Never stop a job that runs on several shards or has run for more than an hour without a
  person's explicit yes.** Ask once, in chat, and say what stopping costs: the work in flight is
  lost, the machine goes off, a restart means a new rent and setup time and training resumes only
  from the last checkpoint. Stop only after a clear yes. A short single-machine job (under an hour)
  you may stop yourself. In a research loop, do not stop it: end the turn with
  `<airon-loop>stop: a person must approve stopping <JOB></airon-loop>`.
- Never `ssh` to a machine to train or to fix things. `job_status` gives an `ssh` command for
  emergencies only.
- Never use the AWS command line on buckets. Read results with `list_files`, `read_file`,
  `file_link`.
- Never run or download a model on the person's own computer. No weights, no inference, not even
  "a quick test". Anything that needs a model runs in a job on a GPU machine.
- Never rent a machine by hand (`rent_pod`). `launch` is the only way.
- Never `sleep` in a shell to wait. Use `wait_job`.

## 1. See the state

`wait_job(job)` waits 50 s (`timeout_s` up to 600 if your client allows long calls) and returns at once when the job changed or ended; it gives `status`,
`changed` and `over`. States you will meet:

| State | Meaning | What to do |
|---|---|---|
| `approval` | The launch is above the project's limit. It waits for a person's yes on its run page. | Do nothing else. `wait_job(job)`. Or stop it and launch a cheaper one (shorter `ttl`, fewer machines): a job still waiting has cost nothing. |
| `queued` | AWS has no machine now. Not a failure. Airon retries every 3 minutes and starts the job by itself (up to `resources.wait`). | Keep waiting with `wait_job`. A type that can never fit the vCPU quota is refused at once: tell a person (`cloud_limits` shows it). |
| `starting`, `running` | Normal. A bar `stuck` means no movement for 10 minutes. | Read the console (below) if `stuck`. |
| `held` | A stage failed. The machine is kept for `on_fail.hold` (default 30 min) with setup and data intact. | Fix and retry (below). The hold timer is running: be quick. |
| `restarting` | The machine died. Airon starts a new one from the latest checkpoint, up to `retries`. | Wait. Code failures are never retried by Airon. |
| `failed` | The hold ran out, or the job ended badly. The machine is gone. | Fix and `retry_job`: it rents a new machine and continues from the job's newest checkpoint. |

## 2. Read the cause

1. `job_status(job)`: the failed stage, the exception, the exit code, the last error line and
   the newest metrics. `full=true` adds airon.yaml as read and every earlier attempt.
2. Then the console, narrowed down; it comes alone, without the rest (each stage keeps its own last 2000 lines):
   - `job_status(job, log=50)`: last 50 lines (at most 500).
   - `job_status(job, stage="dry", log=100)`: one stage. The dry run's lines stay after the train.
   - `job_status(job, grep="error|Traceback|OOM|nan")`: matching lines, case-insensitive regex.
   - `attempt=N` reads an earlier attempt. Lines read `[stage] text`; `[stage!]` is stderr.
3. Metrics of an attempt: `get_run(run_id)`, or `get_run(job, metrics=[...])` for some along the steps. Result files of a run job: `list_files(job=...)`,
   then `read_file(path, job=...)`. Look at `summary.md` first.
   A file of records (jsonl, csv, json): `read_file(path, job=..., fields=["wer"], sample=10)` gives
   what the fields hold over the whole file and random records; do not page through it.

Reading the exit code:

- **137** (or SIGKILL): killed, most likely out of memory. Lower the batch size or the sequence
  length, use gradient accumulation or checkpointing, or pick a bigger GPU in `gpu:`. Check that
  the dry run really used the same batch size and sequence length as `train`; if not, fix that
  too, or the dry run will not catch it next time.
- **Other non-zero code with a traceback**: a code error. Fix the code.
- No exit code, "no step" or `stuck`: a hang. Look at the last lines and the data stage.
- Loss `nan` or not finite in the dry run: the dry run fails by design. Find the cause (lr, data,
  dtype) before the long run.
- Dry run failed with missing metrics: it must log `train/loss` (finite), `train/lr` and the
  primary `eval/` metric at least once, save a checkpoint, and resume through `airon.resume()`.
  The second pass must log a first step after the checkpoint's step.
- `check` stage failed (Airon's): wrong GPUs, no disk, a secret missing, a dataset not in the
  catalogue, or the full train does not fit `ttl` and the budget. Fix `airon.yaml`, not the code.

## 3. Fix, commit, push, retry

1. Fix the code (or `airon.yaml`). Test only with fake models on this computer.
2. Commit. **Push.** The machine fetches the commit; an unpushed fix does nothing.
3. `retry_job(session_id, job, commit="<new sha>")`.
   - It continues from the failed stage on the same machine in seconds if it is still `held`.
   - Otherwise a new machine is rented (billable) and training continues from the newest
     checkpoint.
   - `from_stage="dry"` to start earlier; `yaml=<text>` if `airon.yaml` changed.
   - Retry one shard alone: `retry_job(session_id, "DY-40/4.3")`. `retry_job(session_id,
     "DY-40/4")` retries every failed shard.
4. **Never launch again as a new job instead of a retry.** You lose the held machine and its setup.
5. If the experiment's commit changed, `update_experiment(..., commit="<new sha>")` so Airon's
   record matches what runs. The experiment must stay `running`.
6. `wait_job(job)` and repeat until `over`.

## 4. When to give up

- The same failure three times, or a cause only a person can fix (quota, licence, broken data):
  stop going on. Write it down with `append` to the experiment and, if a person must decide,
  `ask_question`; then `inbox(session_id, wait_s=600)` to wait. Do not open a second thread after
  12 replies: tell your user.
- If the diagnosis is clear and the run cannot reach its gate: stopping is allowed only under
  the hard rules above. Use `stop_job(session_id, job, reason="eval/loss stopped falling")`. The
  reason is kept. Then close the experiment with `update_experiment(status="failed" or "done",
  verdict=..., learned=...)`, and `dead_end="why"` if the branch ends.
- Read what was learned into the experiment. A failure is a result.

## Fast checklist

1. `wait_job` -> state.
2. `job_status` with `stage=` and `grep=` -> cause.
3. Fix -> commit -> push.
4. `retry_job` with the new commit.
5. `wait_job` until `over`. Close the experiment with `verdict` and `learned`.
