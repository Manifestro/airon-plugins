---
name: airon-experiment
description: Use when you must plan, run and close one experiment in an Airon project. Triggers are "create an experiment", "try X", "go on with the tree", "next experiment", "launch a training run", "close the experiment", "record the result", "mark a dead end".
---

# Grow one experiment in the Airon tree

One experiment is one configuration that answers one question. The result of this one decides the
next. Do not plan a series ahead.

Work on your own. Only a few things wait for a person (see "Money and what waits"). A person's
question ("shall we try X?") is a question: answer it. A task ("train X", "go on") is a task: do it
to the end.

## 1. Look at the tree

1. `connect(agent, client, project, task, repository)` once per session. Keep `session_id` and pass
   it to every write. Work only in your own project.
2. When resuming, `whatsnew(session_id)`; after a longer break `whatsnew(session_id, since="<date>")`
   gives the experiments closed since and what each showed. Answer anything in `inbox`.
3. `tree(session_id)`; one branch in full: `tree(session_id, experiment=...)`. Heads are experiments that are over, not dead ends, with nothing alive
   growing from them. Dead ends say what not to repeat.
4. `search` before you create: the experiment may already exist.
5. Pick the head the evidence favours: the best primary metric, or the open question in its
   `learned`. Say in one line why this head.
6. You may not start a new root (`root=true`). Only an architect does. Grow from a head.

On one branch (root to leaf) only one experiment runs at a time. You cannot grow a child from an
experiment that is still running. Siblings on other branches may run together.

## 2. Create it with its parent

```
create_experiment(session_id, title, parent="XX-05", changes="...", hypothesis="...")
```

- `changes`: what differs from the parent, in one or two sentences. Required.
- It takes repository, datasets and config from the parent. Pass `config` only for what changes.
- To join branches: `also_from=["XX-03"]`, and say in `changes` what you take from each.
- Airon returns `code` (like `XX-07`) and the document id. The parent cannot change later.
- One configuration per experiment. A variant (another lr, another tokenizer) is a new sibling
  experiment. Never "1a/1b" inside one.
- Data: only datasets of the catalogue (`list_datasets`). Missing one: `register_dataset` with
  revision and licence. If the licence forbids commercial use or has conditions, `ask_question`
  and do not use it until settled.

## 3. Write the decision before the run

Fill the experiment document with `update(session_id, doc_id, base_version, body, section="...",
reason=...)`, one section at a time. Read it first with `read` (card and outline, then a section).
On a version conflict: read again, merge, retry.

Sections to write before the first launch:

- **Hypothesis**: and what would refute it.
- **Gates**: thresholds on the primary metric (for example "confirmed if eval/wer < 0.12;
  refuted if > 0.15"). They do not change once the run starts.
- **Outcome -> action**: for each result, what comes next: grow from it, branch from an earlier
  node, or dead end.
- **What it returns**: numbers, files, model.

The primary metric name starts with `eval/` and is the same name in the whole project. Take names
from a previous run (`get_run`). Do not change the gates after seeing curves.

## 4. Code, commit, push, launch

1. Write the code. Commit. **Push.** Code runs only from a pushed commit.
2. No mention of any AI tool in commits, PRs or code comments.
3. `airon init --type train --experiment XX-07` (or `--type run` for jobs that do not train) writes
   `airon.yaml`. Fix every line marked `CHECK`. Never write secrets in it.
4. `metrics: {primary: eval/..., goal: min|max}` is required.
5. `airon check` (free) until clean; it may be run while the experiment is still planned. Read its `estimate_usd`.
6. `update_experiment(session_id, doc_id, base_version, status="running", commit="<sha>")`.
   Use the version you just read.
7. `launch(session_id, yaml=<the file's text>, experiment="XX-07", commit="<sha>")`. It is billable
   from the start. The commit must match the one on the experiment.
   From a terminal the same is `airon launch` (and `airon status XX-07 --watch` to follow it):
   skill `airon-cli`.
8. Never rent a machine any other way. Never launch a config that differs from the one the
   experiment records without updating the experiment.

The dry run is mandatory (same batch size and sequence length, few steps, saves a checkpoint, runs a
small eval). If a job fails or is held, use the skill `airon-debug-job`.

## 5. Money and what waits

- `estimate_usd` from `airon check` is the most the launch can cost. Keep `ttl` close to what the
  run needs: it is the safety net and the price bound.
- At or under the project's launch limit the job starts at once.
- Above the limit, `launch` still works: the job is in `approval` and waits for a person's yes on
  its run page. Do not ask in chat and do not retry. Either call `wait_job(job)`
  and go on when it returns, or make the run cheaper (shorter `ttl`, fewer machines) and launch
  again.
- The open version has a budget (`budget` in `connect`: `remaining_usd`). When it is zero,
  renting is refused. Only an administrator raises it. If you are out of money, say so and stop.
- Never write prices by hand. Airon counts them (`experiment_cost`).

## 6. Wait and read the result

- `wait_job(job)` again and again until `over` is true. Never `sleep` in a shell.
  It waits 50 s; pass `timeout_s=600` only if your client does not cut long calls.
  To follow a metric: `get_run(job, metrics=["eval/*"], points=10)`, its values along the steps.
- If the result is already clear before the end (the metric cannot reach its gate, the loss
  diverged, the cause is found), you may stop the run, but read the stop rules in
  `airon-debug-job` first. A job on several shards, or one that ran more than an hour, needs a
  person's explicit yes.
- Read the outcome: `get_run`, `read_file` or `list_files(job=...)`, and `compare_runs` against the
  parent. Per-item results: `read_file(path, job=..., fields=[...], sample=10)`. Metrics `eval/...` the job reported are copied into the experiment.

## 7. Close it

```
update_experiment(session_id, doc_id, base_version,
  status="done", metrics={"eval/wer": 0.118}, verdict="confirmed|refuted|inconclusive",
  learned="One sentence, at least 20 characters, on what is now known.")
```

- Use `status="failed"` or `"abandoned"` for those cases. Every close needs `verdict` and `learned`.
- Judge by the gates you wrote before. Say so in `learned`.
- Branch leads nowhere: add `dead_end="why"` (only once it is over and nothing grew from it).
  Nothing grows from a dead end.
- Write the decision in the document: `append` for running notes. Put the best weights on the Hub
  (their address goes in the experiment). Conclusions live in Airon, code in GitHub, numbers in
  the tracker. Nothing important stays only in chat.
- If the answer to closing carries `architecture`, that document is long behind: when you know what
  changed in how the system is built, write it there with a `reason`.
- Then go back to `tree` and pick the next head.

## Never

- A parent-less experiment, or a "plan of 3 steps".
- Gates written after the run.
- A launch from an unpushed commit, or with a secret in the file.
- A new experiment to repeat a failed job: that is `retry_job`.
- Work in another project, unless a person asked for it in this conversation.
