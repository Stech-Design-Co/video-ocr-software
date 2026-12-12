# Environment

The machine, the runtime, and the model server. Verify before assuming — this file records what was
true when written, not a guarantee.

## Machine

- Windows 11 Home (10.0.26200).
- **RTX 5070 Ti Laptop GPU, 12 GB, CUDA 13 (Blackwell)** — the dedicated GPU.
- **Intel iGPU also present.** LM Studio silently picking the iGPU is a recurring, expensive
  mistake; that is why `check_gpu()` exists. Confirm the dGPU before any timed run.

## Python

- Python 3.13 at `C:\Program Files\Python313`. **The dependencies live in that interpreter** — a
  different Python on PATH will not have them.
- Present: `requests`, `cv2` (opencv-python), `numpy`, `PIL` (pillow), `openpyxl`, `httpx`,
  `gradio`.
- V9's `requirements.txt`: `opencv-python`, `numpy`, `pillow`, `openpyxl`, `gradio`, `requests`.
- The back-end deliberately uses `requests`, not the `openai` SDK — `requests` was already present
  and the API surface needed is one POST.
- **Every install needs explicit approval before running.** Do not `pip install` unprompted.

## LM Studio

The whole pipeline depends on it. It must be running with the local server on.

- Base URL: `http://127.0.0.1:1234/v1` (OpenAI-compatible).
- Reader model: `qwen/qwen3-vl-4b` — Q4_K_M GGUF, ~3.3 GB.
- Judge model: `minicpm-v-4_5` — Q6_K, ~7.8 GB.
- Context: 10K is set and is plenty. A stateless single-image read needs well under 2.5K.
- **JIT auto-load / auto-swap works** and is verified. With `judge_swap_mode = "auto"` LM Studio
  swaps models between the reader pass and the judge pass by itself; `"manual"` pauses the run and
  waits for a Continue.
- The back-end echo-checks the model id on every read, because LM Studio will happily serve a
  different loaded model than the one asked for and say nothing.

## Ports

- `1234` — LM Studio local server.
- `7860` — the Gradio front-end. A background server holding this port will make a fresh launch
  fail with `address already in use`; the V9 front-end checks and reuses instead of erroring.

## Paths

Project root for this version: `v11\` inside the repo root (`VideoOCR-AI\`). No absolute paths are
recorded here because this file is published.

Sibling directories under the repo root (all read-only reference for V11):
`legacy-v1-to-v6\`, `v7\`, `v8\`, `v9\`, `v10-skipped\`, `video-resources\`, `results\`,
`RepoRoot-README.md`.

## Git

The repo is rooted at `VideoOCR-AI/`. `CHANGELOG.md` and `sessions/` still record history.

## Known editor quirk

VS Code "opened file" events can invalidate a file's read-state mid-session, making an Edit or Write
error out. Re-read the file immediately before editing when that happens.
