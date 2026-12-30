---
name: airon-fresh-eyes
description: Use when research goes in circles. Three closed experiments in a row did not move the goal, the same failure keeps coming back, every new idea is a small variant of the last one, or a person says "we are going in circles", "ходим по кругу", "stuck", "nothing helps", "think again". Runs two independent subagents on the strongest model, an auditor and a fresh mind, before the next experiment.
---

# Fresh eyes: two subagents when the research is stuck

An agent that has worked one problem for hours sees only its own track. Two subagents get
together what it cannot get alone. One reads the code and the Airon record for what was missed.
The other knows only the task and what failed, so it can think of the problem anew.

## When

- In a research loop: after three closed experiments in a row that did not improve the best
  value, or did not bring the goal nearer, use this skill before the next experiment.
- The same error or the same failure mode has come back after a fix.
- The last ideas are variants of one idea (another learning rate, another weight, another seed).
- A person says the work goes in circles. Do it at once.

## 1. Write what was tried (short)

From Airon (`tree`, `read` of the experiments, their `verdict` and `learned`), write a list of
everything tried toward this goal, one line each:

```
- DY-41 top-k 250 vs 60 vs 20: WER 4.1 / 3.9 / 4.0 %, no real change
- DY-42 lower sampling temperature: more empty outputs, WER worse
- ...
```

Put the measured result in each line and nothing else: no theories about why. Add the goal as
written, the numbers to beat (where we are, where the target is), and the hard limits (money,
machines, licence, deadline).

## 2. Two subagents, in parallel, both on the strongest model

Start both at once with the tool for subagents (Agent with `model: "opus"`, or `spawn_agent` with
your own model). Give each its own prompt; neither
sees the other's answer. Wait for both in this turn: do not end the turn with `waiting` while they
run, because a research loop holds the session and their answers cannot reach you then.

**Auditor.** It may read the repository and Airon (read-only: `connect`, `tree`, `read`,
`job_status`, `list_files`, `read_file`, `compare_runs`). Records are judged
by `read_file(path, job=..., fields=[...], sample=20)`. Prompt it with the goal, the list of
what was tried, and:

> Find what this research has missed. Look for:
> - bugs in training, evaluation or data code;
> - evaluation that does not measure what the goal says (different text normalisation, a test set
>   that leaks into training, too few samples for the differences claimed);
> - differences between training and inference;
> - data problems (wrong sample rate, cut audio, wrong labels, a filter that drops the hard cases);
> - settings that were never changed while everything around them was;
> - results that contradict each other.
>
> Give each finding with where it is (file:line, experiment, job) and how to check it cheaply.
> Rank them by how likely they explain the stall. Do not change any file and do not launch
> anything.

**Fresh mind.** No repository, no Airon: only what you write in its prompt. Give it the goal, the
numbers, the limits and the list of what was tried. Then:

> Forget how this has been approached so far. How would you reach this goal from scratch?
> Give 3 to 5 directions that are different in kind from everything on the list, not a new
> setting of the same thing. For each, say why it could work here, the cheapest experiment that
> would show it within a few hours, and what result would kill it.

## 3. Decide and record

- Read both answers. Check each claim of the auditor before believing it: open the file, read the
  job.
- Pick ONE next experiment: a real bug first, then the cheapest strong direction.
- Write a note into Airon on the experiment you grow from, or on the tree:
  - what the two reviews found, in a few lines;
  - what you picked and why;
  - what you set aside.
  The next turn, and the people reading the project, must see why the direction changed.
- Then continue as usual: one experiment, with the judgement written before the run.

Do not run this more than once per stall. If the next three experiments also fail, run it again
with the longer list.
