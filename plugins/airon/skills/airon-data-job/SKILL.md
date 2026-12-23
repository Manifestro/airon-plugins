---
name: airon-data-job
description: Use when a job makes data that later work will read, and above all when only part of it came out. Covers where the outputs go, finishing the missing part after machines died, duplicates, and proving the dataset is whole before the experiment is closed. Triggers are "build the dataset", "process the recordings", "encode the audio", "label the data", "some shards failed", "run the rest", "top up the dataset", "result.dataset already exists", "the outputs are not in the dataset", "no checkpoint of" a data job, "собери датасет", "обработай записи", "доделай остаток", "данные не попали в датасет".
---

# A data job is done when the data is in the dataset

Files in a job's own folder are lost to everyone else: no other job can take them as inputs. The
usual way to get there: a big job loses some machines, the rest is run as small jobs, and those
jobs have no `result`. Every one of them ends `done`, the experiment is closed, and the training
that follows reads a dataset with a large part missing, without any error.

## Before the launch

1. **Write down what must come out**: the list of items (a manifest file in the repository, one
   line per item) and their number. Without it nobody can say later what is missing.
2. **Say where it goes.** Every job that makes data has a `result`:

   ```yaml
   result: {dataset: speech-codes-v0}              # a new dataset
   result: {dataset: speech-codes-v0, add: true}   # more files for a dataset that exists
   ```

   Only a benchmark or a report goes without one. Read the warnings of `airon check`: "No
   result.dataset" on a data job means stop and fix the file.
3. **One job with shards, not many jobs by hand.** `shards: N` splits the inputs, retries one
   shard alone and makes one dataset.
4. **Labels or a manifest kept apart from the audio** go in as a second dataset:
   `inputs: {data: [audio, audio-labels]}`. Each is in `$AIRON_DATA/<name>/`. Shards split only the
   first; the others come whole to every shard, so find a label by its item's name. Do not copy
   labels into the audio's dataset or into the repository to get them on the machine. (Airon says
   "inputs.data must be a dataset name" to a list: it is older and takes one dataset.)
5. **Name outputs after their item** (`<item>.npz`), never by a counter, so a second pass and a
   check can match them.

## When part of it failed

1. **Retry before you relaunch.** `retry_job("DY-44/1.3")` runs one shard again,
   `retry_job("DY-44/1")` every failed one, and the results go to the same dataset.
2. **If a new job is needed** (another machine type, another split), give it only what is
   missing: planned items minus the items in the dataset. List them with
   `list_files(dataset=...)`, or `list_files(job=...)` while there is no dataset yet.
3. **Same dataset, `add: true`.** The files land in the job's own folder inside the dataset
   (`dy-44-2/`), nothing old is overwritten, and Airon copies them to the other regions.
   - "result.dataset already exists" is answered with `add: true`. **Never by removing `result`.**
   - "there is no dataset to add to": the first job never finished, so nothing was registered.
     Finish it with `retry_job`; if that is impossible, ask a person how to register its files.
   - "result must be {dataset: <name>}" in answer to `add`: this Airon is older and cannot add.
     Make a second dataset (`speech-codes-v0-rest`), and say in both notes that they belong together.
4. The scripts that read the dataset must search it by item name in all folders
   (`rglob("*.npz")`), not by a fixed list of `shard-0..11`.

## Before you close the experiment

Compare the plan with the dataset itself, not with the jobs' statuses:

- [ ] Planned items minus items found in the dataset is empty, or every missing one has a reason
      written down (broken source, nothing to keep).
- [ ] Every item has all its files (codes and labels, not only one of them).
- [ ] Duplicates are known: one item may be in several folders after retries. Keep one copy
      through the manifest; do not delete files.
- [ ] A reader sees it whole: the dry run of the next job prints how many items it found, and that
      equals the plan. Make the script fail when items are missing, not print and go on.
- [ ] Airon finished copying between regions. Until then `launch` refuses a reader with "still
      being copied"; wait some minutes and launch again.
- [ ] The dataset's notes say what it is made from, the manifest and its commit, how many items,
      what is missing and why, and the licence (`update_dataset`).

If any line fails, the experiment stays open. "The rest is in the job folders" in the notes is an
unfinished job, not documentation.

## When data already lies in job folders

Do not compute it again. Count it (`list_files(job=...)`), check against the manifest what the
dataset lacks, and tell the person which jobs hold how many items: moving files between stores is
theirs to do or to approve. After the move, fix the manifest's paths, then run the checks above.
