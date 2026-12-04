---
description: "Start a research loop on an Airon project"
argument-hint: "GOAL --project SLUG [--done WORDS] [--metric eval/NAME --goal min|max --target N] [--max-experiments 10] [--budget-floor 20]"
allowed-tools: ["Bash(${CLAUDE_PLUGIN_ROOT}/scripts/loop.py:*)"]
hide-from-slash-command-tool: "true"
---

# Airon research loop

```!
"${CLAUDE_PLUGIN_ROOT}/scripts/loop.py" start $ARGUMENTS
```

If the command above failed, say why in one line and stop: no loop is on.

Otherwise the loop is on and the text above is your first step: do it now. Each time you end a
turn, the next step comes back with fresh figures from Airon, until the goal is met (a closed
experiment reaches the target, or, for a goal in words, you say it is done), the experiment limit
is hit, or the version's money falls under the floor. `/airon:cancel` ends it.

Write `<airon-loop>stop: …</airon-loop>` only when going on would truly waste money or cannot help.
Never to escape hard work.
