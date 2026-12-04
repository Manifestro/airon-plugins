---
description: "Go on with an Airon research loop in this session, after a crash or a closed window"
argument-hint: "[LOOP_ID]"
allowed-tools: ["Bash(${CLAUDE_PLUGIN_ROOT}/scripts/loop.py:*)"]
hide-from-slash-command-tool: "true"
---

# Resume the Airon research loop

```!
"${CLAUDE_PLUGIN_ROOT}/scripts/loop.py" resume $ARGUMENTS
```

If the command above failed, say why in one line and stop: no loop is on.

Otherwise the loop goes on in this session and the text above is your next step. You do not
remember the earlier session: `connect` and `whatsnew` first, then do the step. Each time you end a
turn the next step comes back from Airon, as before. `/airon:cancel` ends the loop.
