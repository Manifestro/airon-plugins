---
name: airon-tracking
description: Use when adding or fixing Airon tracking in a training or eval script ("add airon logging", "track this run", "resume from checkpoint", "dry run fails: no step/loss/checkpoint", "airon.init", "airon sync", "airon doctor"). Covers init, log, progress, checkpoint, resume, credentials and offline use.
---

# Tracking with the airon SDK

`pip install airon` (stdlib only; add it to the lock file the `setup` stage installs). `import airon`.
Every call is safe: tracking never raises into the loop and never blocks it.

## Inside a job (`airon run` or `airon launch`)

- `airon.init()` takes no arguments: it joins the job's run (`AIRON_RUN_ID`, URL and key are set).
- The job decides how the run ends. Do not rely on `run.finish()` to set the outcome.
- Call `airon.resume()` BEFORE `airon.init()` to know where to continue.
- Console is not captured and info lines are hidden in a job; the runner sends every line already.

## Metric names (the dry run checks them)

- Log `train/loss`, `train/lr`, `train/grad_norm` every N steps, and the primary metric (the same
  name as `metrics.primary` in airon.yaml, e.g. `eval/sisdr`) at every evaluation and once at the end.
- Sections: `train/`, `eval/`, `test/`, `data/`, `speed/`, `sys/`; lower snake_case, unit in the name
  (`_db`, `_s`, `_pct`). Other sections print a warning. Validation is `eval/`, never `val/`.
- One metric, one name in the whole project: reuse names from a previous run.
- `step` is the global optimizer step, monotonic. After a resume continue from the checkpoint step,
  never from 0. Log eval with the training step it was computed at.
- Values: numbers, numpy/torch scalars, one-element tensors. `NaN` and infinity are recorded as a signal.
  Strings, lists and multi-element tensors are dropped. A nested dict is flattened to `a/b`.
- Metrics logged under `eval/` during the `eval` stage are copied into the experiment.

## API (checked against the code)

- `run = airon.init(project=, name=, config=, experiment=, tags=, notes=, total_steps=, total_epochs=, resume=, run_id=, mode=, url=, api_key=)`
  Also usable as `with airon.init(...) as run:` (exception marks it failed, Ctrl-C killed).
- `run.log(metrics, step=None, epoch=None, samples=None, tokens=None)`; `airon.log(...)` does the same
  on the current run. `samples` and `tokens` are the amount per ONE step (gives samples or tokens per second).
  Without `step` an internal counter is used; pass `step` whenever you log less often than every step.
- `run.progress(step=, total_steps=, epoch=, total_epochs=)`: progress without metrics.
- `run.config.update(...)` and `run.config[k] = v`: put the full config and the seed in. Keys that look
  like secrets are masked. `run.summary[k] = v` for values shown on the run page.
- `run.checkpoint(path_or_uri, step=None, label=None, **metrics)`. In a job a local file or folder is
  copied at once (overwrite it freely) and uploaded in the background to Airon's store. A URI
  (`hf://`, `s3://`) or a call outside a job only records a pointer. Use `label="best"` for the best.
  Each job keeps its last two checkpoints and the latest `best`.
- `airon.resume()` returns a local path to continue from, or `None`. The dry run's second pass sets
  `AIRON_RESUME`; a retry after `train` began gets the job's newest checkpoint. A script that ignores it fails the dry run.
- `airon.fetch(uri)` downloads any stored checkpoint (cached).
- Non-training stages: `airon.track(items, "name", unit="files")`, `airon.progress("name", done, total, unit)`,
  `airon.metric(wer=0.142)` (shown as `<stage>/wer`). tqdm bars need nothing. From bash:
  `echo "::airon progress name=resample done=400 total=3000 unit=files"`. They print nothing outside a job.
  A job that is not training always reports one bar for its whole work (the outer loop, one fixed
  name, `done` may be a fraction): that bar is the job's progress and time left, and across shards
  Airon sums them. A new bar name per file or pack shows only the current piece.
- Shards: `airon.shard(items)`, `airon.shard_info()`, `airon.output(path)`, `airon.outputs()`.
  In a `type: run` job write results to `$AIRON_OUTPUT`; data is in `$AIRON_DATA`.

## Minimal complete loop

```python
import airon

ckpt = airon.resume()                                  # before init; None on a fresh start
state, start = load(ckpt) if ckpt else (init_state(), 0)   # start = checkpoint's global step

run = airon.init()                                     # outside a job: airon.init(project="p", total_steps=total)
run.config.update({**cfg, "seed": cfg["seed"]})

best = float("-inf")                                   # flip the comparison when goal is min
for step in range(start, total):
    loss, gnorm = train_step(state, next(batches))
    if step % log_every == 0:
        run.log({"train/loss": loss, "train/lr": lr_at(step), "train/grad_norm": gnorm},
                step=step, samples=batch_size)
    if step % eval_every == 0 or step == total - 1:
        score = evaluate(state, slice_size)            # small slice when --max-steps is set
        run.log({"eval/sisdr": score}, step=step)      # same name as metrics.primary
        path = save(state, step)                       # file or folder
        run.checkpoint(path, step=step)
        if score > best:
            best = score
            run.checkpoint(path, step=step, label="best")
run.finish()
```

For the dry run keep `eval_every` and the checkpoint cadence small enough that at least one eval and
one checkpoint happen within `--max-steps`. On the resumed pass the first logged step must be larger
than the checkpoint step, so save step `s` and continue at `s + 1`.

## Credentials (outside a job)

- `export AIRON_URL=https://...` (no `/v1`) and `export AIRON_API_KEY=...`, or run `airon login`
  once (saves to `~/.config/airon/credentials.json`). `init` arguments beat env vars, which beat the file.
- Never print, log or commit the key. Inside a job the key is already set.
- `airon doctor` checks address, key, reachability and protocol version and writes a tiny test run.
  Run it first when nothing shows up on the server.
- `AIRON_PROJECT` sets the default project (else the directory name).

## Offline

- No server configured, or `AIRON_MODE=offline`: the run is written to `~/.cache/airon/runs/<run id>/`
  (`AIRON_DIR` moves it). A lost connection uses the same folder and uploads by itself later.
- `airon sync` uploads what is left; `--force` also uploads runs that look alive.
- `AIRON_MODE=disabled` (or `mode="disabled"`) makes every call a no-op. In `torchrun` only rank 0
  logs unless `rank_zero_only=False`.
- Install a `SIGTERM` handler before `airon.init` so the SDK can chain it.
