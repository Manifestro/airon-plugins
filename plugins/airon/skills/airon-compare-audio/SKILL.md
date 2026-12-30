---
name: airon-compare-audio
description: Use whenever a person should listen to recordings and judge them, such as voices of several speech models, two checkpoints, or your own model against ElevenLabs or OpenAI. Makes a public page in Airon with a score and a comment for each recording, blind or with names, and reads the scores back. Triggers are "compare the voices", "which one sounds better", "let me listen", "listening test", "blind test", "A/B the audio", "MOS", "send me the samples", "сравни голоса", "дай послушать", "какой голос лучше", "слепой тест", "сделай ссылку на аудио".
---

# A person listens on a page, not in a folder

Files sent one by one are played in any order, with the model in the file name, and the opinion
stays in a chat. `compare_audio` makes one link: the text, the recordings under it, a score from 1
to 5 and a comment for each. The scores come back with `audio_scores`.

If these tools are missing, this Airon is older: say so, and do not build a page of your own.

## Before the page

1. **Choose the texts by a rule set before listening** (every tenth of the test set, or one per
   kind: question, number, name, long sentence). Never the ones that came out best. 5 to 15 texts
   are enough for one sitting.
2. **The same text for every model**, word for word, and as close a voice as each allows.
3. **Make the recordings alike**: one file kind, one sample rate, equal loudness, no long silence
   at the start. Otherwise the listener scores loudness, and in a blind test guesses the model.
   For example `ffmpeg -i in.mp3 -af loudnorm=I=-19:TP=-2 -ar 24000 -ac 1 out.wav`, for every
   model, not only the odd one.
4. **Listen for broken files by measure**: length above zero, not silent, not cut.
5. **Nothing private.** Anyone with the link can open the page: no recordings of customers, no
   real names or numbers in the texts.

## Blind or not

The person's word decides. If they gave none:

- **Blind** (`blind=true`, the default) when the scores choose something: a release, a
  checkpoint, "are we better than X". Letters stand for models, shuffled for each text.
  `reveal=true` shows the names once the listener has finished; `reveal=false` never does, for when
  others will still listen and may talk.
- **With names** (`blind=false`) when they want to know what they hear: a demo, a search for
  defects in one known model.

In a blind test the models are not named anywhere the listener looks: title, note, texts, chat.

## Making it

```
compare_audio(
  session_id, title="Which voice sounds more alive", experiment="DY-52",
  note="Judge intonation and pauses, not loudness.",
  texts=[{"text": "Your order is on its way.", "clips": [
    {"model": "Ours 2",      "job": "DY-52/1", "path": "wav/ours2/001.wav"},
    {"model": "Ours 1.3",    "dataset": "voices-13", "path": "001.wav"},
    {"model": "ElevenLabs",  "file": "out/eleven/001.wav"}]}])
```

- `file` is on your machine. Run the `run` line of the answer in the folder those paths start from;
  the page stays shut until every recording has arrived. `audio_scores` says what is
  missing and gives the command again if it was lost.
- Act on `warnings` before giving the link: make the recordings again and call once more.
- Open the url once to see that it is ready, but do not score.
- Give the person the url, how many texts there are, and what to listen for. In a blind test, no more.

## Reading the scores

`audio_scores(session_id, listening_id)` gives each model's mean, in how many texts it was the
best, and the comments.

- Report it with its size: "Ours 2: 4.1, ElevenLabs: 4.4; 1 listener, 12 texts". One listener is an
  opinion, not a measurement. A gap of a few tenths on a dozen texts is no difference: say so.
- Read the comments for causes ("rushes", "metallic"): they say what to change next.
- Write the outcome into the experiment (`append`), with the page's id.
- When it is over, `close=true`: the link stops working, the scores stay.
