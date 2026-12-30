# airon-plugins

The plugin marketplace for [Airon](https://github.com/Manifestro/airon): plugins that let a coding
session work an Airon project.

## Install

In Claude Code:

```
/plugin marketplace add Manifestro/airon-plugins
/plugin install airon@airon
```

Updates: `/plugin marketplace update airon`.

In Codex:

```
codex plugin marketplace add Manifestro/airon-plugins
codex plugin add airon@airon
```

Then start Codex, open `/hooks` and trust the hooks of `airon`: until then the skills work, but the
guards and the research loop do not. Updates: `codex plugin marketplace upgrade airon`, then
`codex plugin add airon@airon` again; changed hooks are trusted again.

The plugin needs an Airon developer key: `AIRON_URL` and `AIRON_API_KEY` in the environment, or
`airon login`.

## Plugins

| Plugin | What it does |
|---|---|
| [airon](plugins/airon) | Research loops (`/airon:loop`, `/airon:cancel`), skills for experiments, `airon.yaml`, tracking and failed jobs, and guards against stopping long jobs unasked, reaching machines by hand, running models locally and tool names in commits. |

## Releasing

Raise the version in `plugins/airon/.claude-plugin/plugin.json`, `plugins/airon/.codex-plugin/plugin.json`,
`VERSION` in `plugins/airon/scripts/loop.py` and `.claude-plugin/marketplace.json` (a test compares them),
merge to `main` and tag `vX.Y.Z`. Users get it with the update commands above.

## Tests

```
pip install pytest && python -m pytest -q tests
```
