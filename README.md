# airon-plugins

The plugin marketplace for [Airon](https://github.com/Manifestro/airon): plugins that let a coding
session work an Airon project.

## Install

```
/plugin marketplace add Manifestro/airon-plugins
/plugin install airon@airon
```

Updates: `/plugin marketplace update airon`.

The plugin needs an Airon developer key: `AIRON_URL` and `AIRON_API_KEY` in the environment, or
`airon login`.

## Plugins

| Plugin | What it does |
|---|---|
| [airon](plugins/airon) | Research loops (`/airon:loop`, `/airon:cancel`), skills for experiments, `airon.yaml`, tracking and failed jobs, and guards against stopping long jobs unasked, reaching machines by hand, running models locally and tool names in commits. |

## Releasing

Raise `version` in `plugins/airon/.claude-plugin/plugin.json` and in `.claude-plugin/marketplace.json`,
merge to `main` and tag `vX.Y.Z`. Users get it with `/plugin marketplace update airon`.

## Tests

```
pip install pytest && python -m pytest -q tests
```
