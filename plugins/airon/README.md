# airon plugin

Works an Airon project from a coding session: research loops, skills for the usual Airon tasks,
and guards that stop a few things an agent must not do.

## Install

From the repository's marketplace:

```
/plugin marketplace add Manifestro/airon-plugins
/plugin install airon@airon
```

Or load it straight from a checkout, for one session:

```
claude --plugin-dir path/to/plugins/airon
```

### Codex

```
codex plugin marketplace add Manifestro/airon-plugins
codex plugin add airon@airon
codex mcp add airon --url https://<your airon server>/mcp --bearer-token-env-var AIRON_API_KEY
```

The last line gives Codex Airon's own tools, if it does not have them yet; keep the name `airon`.
Start Codex, open `/hooks` and trust the hooks of `airon`: Codex skips a plugin's hooks until then,
and with them the guards and the research loop. What differs from Claude Code:

- The commands below are the skill `airon-loop`: ask for it in words, or name it with `$`.
- Codex cannot ask you from a hook. Where the table under "Guards" says "asks you first", the call
  is refused, and you stop the job on the project's page or with `airon stop`.

## Credentials

The plugin talks to your Airon server with a developer key (a tracker key cannot run a loop).
Either set

```
export AIRON_URL=https://<your airon server>
export AIRON_API_KEY=<developer key>
```

or run `airon login` once: the plugin reads what it saves in the same place the `airon` command does.

## Commands

- `/airon:loop GOAL --project SLUG [--done WORDS]` starts a research loop toward any goal: prepare
  a dataset, finish a migration, train a model. The agent works the project one step a turn and
  says when the goal is done. Add `--metric eval/NAME --goal min|max --target N` when the goal is
  a number: then Airon itself ends the loop when a closed experiment reaches the target. Either way
  it also ends at the experiment limit (`--max-experiments`, 10) or the budget floor
  (`--budget-floor`, $20). People follow, change and stop it on the project's page.

  ```
  /airon:loop Prepare post-train data: DuplexChat first, then the rest --project dy --done "every dataset is in the catalogue"
  /airon:loop Lower WER on the test set --project dy --metric eval/wer --goal min --target 0.1
  ```
- `/airon:resume [LOOP_ID]` goes on with the loop of this directory (or the one named, from the
  project's page) in this session: after a crash, a closed window or a restart. Jobs keep running
  meanwhile; nothing is lost.
- `/airon:cancel` ends the loop that is on in this directory.

While the agent waits for a job, a person or a machine, it ends its turn and the plugin waits for
it: it asks Airon once a minute whether anything changed (a job's stage or end, an experiment, a
question, the loop itself) and wakes the agent only then, or after 15 minutes to check in. Waiting
costs no model time. `AIRON_LOOP_POLL_S` and `AIRON_LOOP_WAIT_S` change the two intervals.

## Skills

In `skills/`:

- `airon-experiment`
- `airon-debug-job`
- `airon-loop`: starts, resumes and ends the research loop where the commands above do not exist
- `airon-yaml`
- `airon-tracking`
- `airon-cli`: start, follow, retry and stop jobs with the `airon` command; `airon sync` for runs saved offline
- `airon-prepare-once`: data that every job prepares the same way is made once as a dataset; Airon's `warm_up` note says when a job spent its time before the first training step
- `airon-fresh-eyes`: when research goes in circles, two subagents (an auditor of the code and record, and a fresh mind given only the task and what failed) before the next experiment
- `airon-data-job`: a job that makes data is done when the data is in the dataset; where outputs go, how to finish the missing part with `add: true`, and what to compare before the experiment is closed
- `airon-job-watch`: a job from launch until the machine is off: one watcher (`scripts/watch_jobs.py`, a line per event), a short line to the person for each stage, failures fixed and retried, links only after the check on the GPU
- `airon-compare-audio`: when a person should listen and judge, one public link with every text said by each model, a score and a comment for each, blind or with names; the scores read back with `audio_scores`
- `airon-wrap-up`: when the person says "округляйся" (or "wrap up"), a summary from evidence (done, checked and how, not checked, decisions, what is left, where it lies) saved as a note in Airon and shown in the chat

## Guards

A `PreToolUse` hook (`scripts/guard.py`) checks the agent's calls before they run. It needs only
`python3` (3.9 or later), answers at once, and when it fails for any reason it lets the call through.

| Call | What happens |
| --- | --- |
| `stop_job` of a job on several shards, or one that has run over an hour, or one that cannot be read | asks you first: stopping loses the work in flight and a restart means a new machine |
| `stop_job` of a short single-machine job | goes through |
| `ssh`, `scp`, `sftp`, `rsync` over ssh or to `host:path`, and the AWS CLI (`aws`) in a Bash command | denied: describe the work in `airon.yaml` and use `launch` |
| Downloading or running models on this computer (`huggingface-cli download`, `hf download`, `ollama run`/`pull`, `vllm serve`, `python -c` with `from_pretrained` or `snapshot_download`, `git lfs pull` or `git clone` of Hugging Face repositories, `curl`/`wget` of `huggingface.co/.../resolve/...`) | denied: run it as an Airon job with `launch` |
| `git commit` or `gh pr create`/`edit` whose message mentions an AI tool, "Co-Authored-By" or "Generated with" | denied: commits are written as the person's own |

Only command positions are checked, so words inside strings (`git commit -m "fix ssh docs"`) pass.

### Escape hatch for models

If you run the agent itself on a GPU machine, set `AIRON_ALLOW_LOCAL_MODELS=1` in its environment.
That turns off the model rule only; the other guards stay on.
