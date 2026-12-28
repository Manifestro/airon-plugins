---
name: airon-job-watch
description: Use to run Airon jobs from launch until the machine is off so that the person always knows what is happening and nothing fails in silence. Use whenever a job (training, evaluation, data, a demo or a web page on a GPU) is being launched or is running, and when the person asks how it is going or wants a demo with a link. Triggers are "launch", "retry", "held", "failed", "how is the training", "is it down", "start the demo", "give me the link", "watch the machine", "turn the machine off", "запусти", "что там с машиной", "что с обучением", "упало?", "подними демо", "дай ссылку", "следи за машиной", "выключи машину".
---

# Watch every job to its end

The person can say at any moment which stage each job is in. A failure is fixed and retried without
being asked. No machine runs without work. A link is given only after the job's own check on the GPU
has passed. Write to the person in their language.

## 1. Launch

1. Test the code without a GPU first (the project's self-test, small checks on fake data). Then
   `airon check <file>`, commit, push, and only then launch. On a network error look with
   `job_status` whether the job was made before you launch again, or two machines are paid for.
2. The job has a `dry` stage that prints short JSON lines: what was checked and which numbers came
   out.
3. The experiment exists before the launch and says what changes, what should come out and how it
   will be judged (skill `airon-experiment`).

## 2. One watcher, always on

The plugin has a script that prints one line per event. In this skill's folder it is
`../../scripts/watch_jobs.py`; use its absolute path. It needs only `python3` and the server and
key of the `airon` command.

```bash
python3 -u <plugin>/scripts/watch_jobs.py --file <scratchpad>/jobs.txt
```

- Write the jobs into `jobs.txt`, separated by spaces (`DY-40/2 DY-41/1`; a shard is `DY-40/2.3`).
  The file is read again every minute: to follow another job, rewrite it, do not restart.
- Start it with a tool that wakes you on every line (Monitor), with the longest timeout it allows,
  described by the job and its purpose ("DY-40/2, training on clean endings"). Without such a tool
  use `wait_job(job, timeout_s=600)` again and again.
- **Exactly one** watcher. If you start a new one, stop the old one, or every event comes twice.
  When it times out while jobs still run, start it again at once. It ends by itself when every job
  in the file is over.
- Never wait with `sleep`. Inside a research loop (`/airon:loop`) do not start it: the plugin waits
  for you there.
- Options: `--every 500` (a line every N steps), `--stall 6` (minutes without a step).

## 3. One short line to the person for each event

Which job, which stage, what comes next and how long, if Airon says so (`eta_seconds`). Do not
invent a time.

| Event | Say or do |
|---|---|
| `status queued` | no free machine yet; Airon starts it by itself |
| `status approval` | a person must say yes on the run page: give the link |
| `starting`, `setup`, `data` | got a machine; installs; brings the data |
| `dry` | the built-in check is running |
| `run`, `train` | the real work has begun |
| `step N` | steps done of all, speed, time left. After an evaluation read its number (`get_run(job, metrics=["eval/*"])`) and compare it with the bar set before the launch |
| `new best checkpoint` | one line |
| `STALL` | read the console now: a long evaluation is normal, a hang is not |
| `watch error` | Airon did not answer; if it repeats, tell the person the job is not being watched |
| `held`, `failed` | section 4 |

## 4. It failed: fix and retry without asking

Follow the skill `airon-debug-job`. In short:

1. Find the cause in the console and the code, not by guessing: `job_status(job, stage=...,
   grep="Error|Traceback")`.
2. Prove the fix without a GPU on fake data. Commit, push, `retry_job(job, commit=<new sha>)`.
   Never a new `launch` instead of a retry.
3. A retry runs the stages of the job's **original** `airon.yaml`. If you changed the file, pass it:
   `retry_job(..., yaml=<text>)`, or the change does nothing.
4. Tell the person in one sentence: what failed, why, what was fixed, from which stage it goes on.
5. The same failure three times, or a cause only a person can fix: stop and say so.

## 5. Are the numbers believable?

- Two different models with the same number to the last digit mean a broken check, not a result. A
  usual cause: the checkpoint was found by a piece of its path that is in the path of every model,
  so one model was compared with itself. Look for it by its path **inside** the models folder, and
  print which file was loaded.
- Run one or two examples in `dry` before the whole set.
- Report only what was measured. If a number does not measure what the person asked about, say so
  ("this shows the model is not broken; it does not measure artefacts").
- Correct yourself when something you said was wrong, without being asked.

## 6. Demos, pages and links

- Only when the person asks, on the machine type the project uses for it.
- Give the link after `dry` passed on the GPU and the address is in the console, never before.
- With the link give the honest numbers of the check, what works and what does not, and the price of
  an hour.
- What people save on the page must be written to the job's outputs, not kept in memory. If it is in
  memory, do not restart or stop the page until they have taken it.

## 7. Switch the machine off

- A finished job switches its machine off by itself. Check it: `up: false` in `job_status`.
- A demo or page nobody needs: ask, then `stop_job` with a reason. "Turn it off" from the person is
  the yes.
- Any other job on several shards, or one that has run for over an hour, is never stopped without
  the person's clear yes: say what stopping costs.
- Never keep a machine "just in case".

## 8. Write it down and close

- `append` the result to the experiment: numbers, a table of before and after, the mistakes found.
- Close it with `update_experiment`: `status`, `verdict` and `learned`, one sentence with numbers.
- Data the job made is a dataset in the catalogue with its licence and `commercial_use`, and is whole
  (skill `airon-data-job`).
