---
description: "End the Airon research loop in this folder"
allowed-tools: ["Bash(${CLAUDE_PLUGIN_ROOT}/scripts/loop.py:*)"]
hide-from-slash-command-tool: "true"
---

```!
"${CLAUDE_PLUGIN_ROOT}/scripts/loop.py" cancel
```

Say in one line what the command above reports. Jobs that are running keep running: stopping one
is a separate decision.
