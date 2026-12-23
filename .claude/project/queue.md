# Queue

What's next, in order. One heavy job at a time on the laptop (GPU runs alone).

1. License and third-party notices, on the owner's word.
2. OCR-specific models through the bench.
3. The professor's samples, and a way to run this for a Mac user (`inventory/arc.md`).
4. End goal (owner, 2026-12-20): fully native, no Python. The window is done in v10; the engine is still Python. It
   gains startup time and memory, not scan speed: the model and OpenCV are already native.

## Later
- IMG_7448 and IMG_7449 score low (21% and about 50%), off by 0.1-0.3 and unflagged, on a display that changes every second.
  Put down to reference timing (state.md). Score these clips within 1 s.
- In-app cropping, and an editable queue of several jobs.
- A confidence cutoff per digit, once a digit has 10 or more errors in the bench.
- Repackaging the tool as a ComfyUI node.
