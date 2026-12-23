---
name: airon-prepare-once
description: Use before launching a training or evaluation job whose script downloads, unpacks, decodes, resamples, selects or encodes data before it starts working, and whenever Airon reports that a job spent its time before the first training step. Triggers are "prepared audio in", "unpacking", "extracting the archive", "45 min before the first step", "the next experiment uses the same data", "why does every job take so long to start", "warm_up" in job_status.
---

# Prepare data once, train many times

The work that does not change between experiments (download, unpack, decode, resample, select a
subset, cut, encode to codes or features) runs once, as its own job. It is saved as a catalogue
dataset, and every later job takes it ready. A job that rebuilds the same hundreds of hours of
audio for 15 minutes and then trains for 10 pays for the same work again on every run. Over a series of
experiments that adds up to whole days of machine time.

## When to do it

- Before a `launch`, look at what the script does before its first training step. Any part that
  is the same for this experiment and the next belongs in a dataset.
- Airon says so after a job. `job_status` has `warm_up: {before_training_s, whole_s, note}`, and
  the loop shows the note: "N min of M min went before the first training step". When the note is
  there and the next job would prepare the same thing, stop and do this first.
- A series is coming (sweeps, ablations, seeds, a research loop). Prepare first, then launch the
  series.

## How

1. **Look in the catalogue first.** `list_datasets` / `get_dataset`: the prepared form may already
   exist. Use it.
2. **One experiment for the preparation.** It changes nothing in the model; it produces the
   dataset. Its job is `type: run`:

   ```yaml
   experiment: DY-44
   type: run
   gpu: g5.2xlarge          # or a CPU machine when nothing needs a GPU
   inputs: {data: speech-raw}
   run: python scripts/prepare.py --out $AIRON_OUTPUT
   result: {dataset: speech-16k-v0}   # the outputs become this catalogue dataset
   ```

   It reports one progress bar for the whole job (skill `airon-yaml`). Shards (`shards: N`) split a
   big preparation across machines.
3. **Save the finished form,** the one the training reads directly. Cut, resampled and encoded,
   in a few large files (parquet, tar or npy shards of a few hundred MB), not the archive it came
   from. A subset used for training ("30 minutes of a speaker", "the 8 k pairs") is a dataset of
   its own, with a name that says what it is: `speech-16k-v0`, `speaker-a-30min-codes`. Write the
   recipe (script, commit, arguments) and the licence into the dataset (`update_dataset`).
4. **Training takes it ready:** `inputs: {data: speech-16k-v0}`. The script reads `$AIRON_DATA` and
   starts stepping within a minute or two. It does not unpack, decode or select again. If the
   script still has the preparation code, it runs only when the prepared files are missing, and
   says so loudly.
5. **Version, do not overwrite.** A changed recipe is a new dataset (`-v1`). Old experiments keep
   pointing at what they used. The missing part of the same recipe is not a new version: add it
   with `result: {dataset: speech-16k-v0, add: true}`. Before you close the experiment, prove the
   dataset is whole (skill `airon-data-job`).

## What stays in the training job

Only what changes from one experiment to the next: augmentation drawn at random each step, the mix
of sources when the mix is the thing being tested, and features that depend on the model being
trained.

## Check after the change

The next job's `warm_up.before_training_s` should be a few minutes: machine setup, the download of
the prepared files and the dry run. If it is still long, look at the job's log for what happens
before the first `step` line (`job_status` with `stage=train` and `grep=`), and move that out too.
