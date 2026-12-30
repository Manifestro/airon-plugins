---
name: airon-loop
description: Use only when a person asks to start, resume or end an Airon research loop, that is, to have the agent work a project step by step on its own until a goal is met. Triggers are "start a research loop", "work on it until WER is under 0.1", "запусти цикл", "resume the loop", "cancel the loop", "останови цикл". Where the commands `/airon:loop`, `/airon:resume` and `/airon:cancel` exist they do the same.
---

# The Airon research loop

A loop gives you one step of the goal per turn. When you end a turn, the plugin's Stop hook asks
Airon where things stand and hands you the next step, until the goal is met, the experiment limit
is reached or the money falls under the floor. People follow it on the project's page and may
change or stop it there.

The script is `../../scripts/loop.py` from this skill's folder; use its absolute path. Run it in
the project's folder: it keeps the loop's id in `.claude/airon-loop.local.json` there. It talks to
the Airon server, so in a sandbox without network ask to run it outside the sandbox.

## Start

```
python3 <plugin>/scripts/loop.py start "Prepare the post-train data" --project SLUG --done "every dataset is in the catalogue"
python3 <plugin>/scripts/loop.py start "Lower WER on the test set" --project SLUG --metric eval/wer --goal min --target 0.1
```

- `--project` is required: take it from the person or from `connect`, never guess.
- `--metric`, `--goal` and `--target` go together, for a goal that is a number. Otherwise say with
  `--done` what done means.
- Limits: `--max-experiments` (10), `--budget-floor` in dollars (20).

If it fails, say why in one line and stop: no loop is on. Otherwise the text it prints is your first
step: do it now, then end the turn. The hook brings the next one.

If you end a turn and no next step comes, the plugin's hooks are not on. Tell the person to open
`/hooks`, review and trust the hooks of `airon`, and then resume the loop.

## Resume

```
python3 <plugin>/scripts/loop.py resume [LOOP_ID]
```

After a crash, a closed window or a new session. Without an id it takes the loop of this folder.
You do not remember the earlier session: `connect` and `whatsnew` first, then do the printed step.

## End

```
python3 <plugin>/scripts/loop.py cancel
```

Say in one line what it reports. Jobs that are running keep running: stopping one is a separate
decision.
