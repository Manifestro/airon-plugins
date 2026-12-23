---
name: airon-yaml
description: Use when writing, fixing or reviewing an airon.yaml, when `airon check` reports errors, or before `airon run` / `airon launch` / "launch the job" / "set up the dry run". Covers required keys, stage order, dry run, checkpoints, metrics.primary, datasets, shards and GPU lists.
---

# airon.yaml

`airon.yaml` sits in the repository root. Airon stores a copy at launch and runs that copy. Never put
secrets in it (it is shown to people); secrets come from the pod secret.

Start with `airon init --experiment DY-40` (add `--type run` for a job that does not train). It writes
a commented file. Fix every line marked `CHECK`. Do not invent keys: an unknown key is an error.

## Required

- `resources.gpu`: an instance type (`g5.xlarge`) or a list, first choice first. Required to launch.
- The main command: `stages.train` (long form) or `run:` at the top (short form).
- `metrics: {primary: eval/<name>, goal: max|min}` for a job that trains. Lower case, must start with
  `eval/`. Missing it is an error for `launch`, only a warning for `airon run`.
- `experiment: DY-40` (or pass `--experiment`). The experiment must be `running`.

Everything else has a default. Two forms exist; do not mix them for the same thing:

```yaml
# long form                      # short form (gpu, disk, ttl, wait, shards, setup..merge at the top)
resources: {gpu: g5.xlarge}      gpu: g5.xlarge
stages: {train: python t.py}     run: python t.py      # means train when type is train
```

`type: run` is for work that trains nothing (download, transcribe, compare). Then `run:` is required,
`train` is an error, and `metrics` and `checkpoint` are not needed. `result: {dataset: new-name}` makes
the outputs a new catalogue dataset; `result: {dataset: existing-name, add: true}` adds them to one
that exists. Without `result` the files stay in the job's folder and no other job can read them:
right for a benchmark, wrong for data (skill `airon-data-job`).

A `type: run` job must report its progress, or people see only "running" for hours. Report the
whole job as one bar that runs from start to end (its outer loop: files, packs, batches), and the
current piece as a second bar if useful; keep each bar's name the same for the whole run (not one
name per file). In Python: `for f in airon.track(files, "files", unit="files")`; from bash:
`echo "::airon progress name=packs done=3.4 total=14 unit=packs"` (`done` may be a fraction).
Airon shows each bar with time left, and for a sharded job adds them up into one share and an end
time. Free numbers (hours processed, failures) go in `::airon metric audio_h=112.3`. Your own JSON
log lines are kept but not read as progress.

## Stages (fixed order, first failure stops)

`clone` (Airon) > `setup` > `data` > `check` (Airon) > `test` > `dry` > `train` (or `run`) > `eval` > `merge` (shards only) > `finish` (Airon).
Never write `clone`, `check` or `finish`. Commands run with `bash -eo pipefail` in the repo root.
`stages.merge` is dropped with a warning when `shards` is 1.

## Dry run (do not skip)

- Same command as `train`, same batch size, sequence length and model. Only the step count differs
  (`--max-steps 50`). Otherwise an out-of-memory error is not caught.
- It must log steps with the SDK, every loss finite, `train/loss`, `train/lr` and the primary metric
  at least once (run evaluation on a small slice), and save at least one checkpoint.
- Airon runs it a second time with `AIRON_RESUME` set to that checkpoint; the script must read it with
  `airon.resume()` and continue past the checkpoint step. A script that ignores it fails the dry run.
- `train` does not start without a passed dry run. A `train` job with no `dry` only gets a warning.
- The dry run has its own `$AIRON_OUTPUT`, uploaded to the job's `dry/` folder.

## Other keys

- `checkpoint: {every: 30m, from: DY-40/2@best}`: `every` at least `1m`. `from` is optional:
  experiment, job (`DY-40/2`) or `s3://`, with `@best`, `@last` or `@<step>`. `to` is ignored.
  Without a `checkpoint` block you get a warning: a dead machine loses everything.
- `datasets: [name]`: catalogue names (`list_datasets`). Licence must be recorded, and commercial use
  not `no`. For data on the machine prefer `inputs: {data: name, models: [DY-40, DY-41/2@last]}`;
  the script then reads `$AIRON_DATA` and `$AIRON_MODELS/<id>/`. Several datasets are a list,
  `data: [audio, labels]`: each in `$AIRON_DATA/<name>/`, and shards split only the first. Do not mix this form of `inputs`
  with the other form (`inputs: {setup: [requirements.lock]}`, files that decide whether a passed stage can be skipped).
- `estimate: {steps: 15000}`: steps of the full train; lets `check` after the dry run test that it fits `ttl` and budget.
- `env: {NAME: value}`: plain values; names starting `AIRON_` are refused; no secrets.
- `on_fail: {hold: 30m}`: keep the machine after a failure so `retry` reuses it. Default 30m.
- `keep: 0`: keep the machine after success. `quiet_ok: 20m`: silence plus idle GPU means stuck.
- `retries: 2` (0 to 5): restarts only when the machine itself dies, never for failing code.
- `resources`: `disk` GB (20 to 4000 local; AWS has its own maximum, default 100), `ttl` 10m to 48h
  (default 12h; also the price cap, keep it near what the run needs), `wait` up to 48h (default 6h,
  0 fails at once), `shards` 1 to 64.
- Durations: `90`, `90s`, `20m`, `12h`, `2d`.

## GPU lists and shards

- `gpu: [g7e.4xlarge, g7e.2xlarge]`: each machine takes the first type with room. The code must work
  on every listed type. The cost check counts the dearest.
- `shards: 8`: shard 0 runs alone; when its dry run passes, 1 to 7 start and skip `test` and `dry`.
  In code use `airon.shard(items)` (same items, same order everywhere) and `airon.output(path)`.
  A `merge` stage then runs once on one more machine with `airon.outputs()` and `airon.fetch(uri)`.
  `airon run` ignores shards (warning).

## Validate, then run

1. `airon check` validates with the server (free, runs nothing). Repeat until `ok`. Read warnings and
   `estimate_usd` (an estimate above the project's launch limit makes the launch wait for a person).
2. `airon check --local` checks the file for `airon run` (no `resources.gpu` needed).
3. `airon run [--from STAGE]`: runs all stages on this machine, reports to Airon. No rented GPU.
4. Commit and push first: the machine clones the pushed commit. Then `airon launch` (billable).
   Agents use the MCP `launch`, `wait_job`, `job_status`, `retry_job`, `stop_job`.
5. After a failure fix, push, `airon retry DY-40 [--from STAGE] [--commit C | --same-commit] [--file airon.yaml]`.
   `airon status DY-40 --watch`; `airon stop DY-40` (ask the user first if it is a long multi-machine job).

## Common check errors

| Message | Fix |
|---|---|
| `Unknown key 'x'` | Remove or rename; the error lists the known keys. |
| `metrics.primary is required for a job that trains` | Add `metrics: {primary: eval/wer, goal: min}`; log that name in the loop. |
| `metrics.primary must be an eval/ metric in lower case` | Use `eval/snake_case`, never `val/`. |
| `resources.gpu is required to launch` / `is not allowed here` | Use one of the allowed types shown in the message. |
| `stages.train is required` | Add `train:` or `run:`. For a non-training job set `type: run`. |
| `stages.clone: Airon runs this stage itself` | Delete the stage. |
| `gpu, ...: put them in resources, or drop resources` | Use one form only. |
| `There is no experiment` / not running | Check the id; start it with `update_experiment(status="running")`. |
| `datasets: 'x' is not in the catalogue` / licence not recorded | `register_dataset` / `update_dataset` first. Commercial use `no`: ask a person. |
| `checkpoint.from: ...` | Name an existing checkpoint; add `@best`, `@last` or `@<step>` as the message lists. |
| `resources.ttl must be a duration from 10m to 48h` | Write `12h`, not `12 hours`. |
| `env.X: ... AIRON_ names are taken` | Rename the variable. |
| `No checkpoint` / `No dry stage` (warnings) | Add them; the dry run cannot prove resume without a checkpoint. |
