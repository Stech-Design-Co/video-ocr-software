# Cut list

What was dropped and why, so it isn't re-proposed.

- **Reading several frames at once in the model.** Up to 28% faster, but it moves the confidence values (lessons.md).
- **Scoring sharpness on shrunk frames.** Picks different frames.
- **Forcing `NN.N` while the model writes its answer.** Hides dropped decimals that are flagged today.
- **Second opinion on flagged frames only.** Its disagreements also flag frames that look fine on their own.
- **Picking frames while the model loads.** Saves under a second per video, and a failed load leaves a half-made run folder.
- **Every first read, then every second opinion, across a queue.** Saves about 20 s per extra video, but no spreadsheet is
  finished until late.
- **A native rewrite for speed.** The model and OpenCV are already native; it would only help startup and memory.
