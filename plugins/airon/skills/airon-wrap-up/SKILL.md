---
name: airon-wrap-up
description: Use when a person ends a piece of work and asks for the outcome. Triggers on "округляйся", "закругляйся", "подведи итог", "итоги", "wrap up", "wrap it up", "sum up what you did". Writes what was done, what was checked and how, what was not checked, decisions, what is left and where the work lies, into Airon as a note and into the chat.
---

# Wrap up: what was done, what was checked, what is left

The person is ending this piece of work. The next session, another repository's agent, or the
person a week from now must learn from one note what happened, without reading this chat. Write
it from evidence, not from memory, and stop working: wrapping up is not the moment to fix one
more thing.

## 1. Collect the evidence

Before writing a line, look:

- **Code**: `git status`, `git log --oneline` for the commits of this session, `git diff --stat`
  for what is not committed. Note the branch, and whether it is pushed.
- **Checks**: the tests, builds, linters, requests and queries you ran in this session, with the
  result you saw. Scroll back for them; do not run them again unless the person asks.
- **Airon**: experiments created or closed (codes), jobs launched and how they ended, documents
  written, questions asked and still open. `whatsnew` and `recent` for the project help.
- **Elsewhere**: deploys, published artifacts, messages sent.

## 2. Write the summary

In the person's language. Fixed sections, in this order; leave a section out only when it would
be empty, except "Не проверено", which is written even as "всё, что сделано, проверено".

```
## Задача
One line: what the person asked for, in their words.

## Сделано
- What changed, each with where: file, commit, experiment code, job, document.

## Проверено
- What was checked, how, and what came out:
  "uv run pytest tests/test_jobs.py — 92 passed", "CS-41 eval/wer 4.1 % on test-kk".
  Only what you ran in this session and saw the result of.

## Не проверено
- What was not run, could not be run here, or was run and failed. A failing test is listed with
  its error, not left out.

## Решения
- What was decided and why, including what was rejected.

## Осталось
- Next steps, open questions, what waits for the person.

## Где лежит
Repository and branch, commits, what is uncommitted, pull request, deploy, artifact links.
```

Rules:

- A claim without evidence goes to "Не проверено", not to "Проверено". "Should work" is not
  checked.
- Numbers come from the run, the job or the experiment, with its code: never round, never from
  memory.
- No secrets, keys, tokens or passwords; no private hosts in a note that others read.
- Short: a line per item. The note is for reading in a minute.

## 3. Save it in Airon

If this session is connected to an Airon project (`connect` was called; call it now if the work
belongs to one and it was not):

- `create` a note titled `Итог: <task in a few words> (<repository>, <YYYY-MM-DD>)`, with the
  summary as its body and tags `wrap-up` and the repository name.
- Decisions that matter beyond this task (a choice of approach, a rule for the project) also go
  as one entry each into the project's Log with `append`.
- Experiments that this work finished and are still `running` or `planned`: close them now with
  their result, or list them under "Осталось" if they are not finished.
- Give the note's id in the chat.

If there is no Airon project for this work, say so and give the summary in the chat only.

## 4. Answer in the chat

Show the same summary. Do not commit, push, deploy, launch or start a new task as part of the
wrap-up; if something is left uncommitted, say so under "Где лежит" and let the person decide.
