# Environment

The machine, the runtime, and the model server. Verify before assuming — this file records what was
true when written, not a guarantee.

## Machine

- Windows 11 Home (build 10.0.26200 when written; re-check).
- **RTX 5070 Ti Laptop GPU, 12 GB, CUDA 13 (Blackwell)** — the dedicated GPU.
- **Intel iGPU also present.** The bundled server picks the NVIDIA card; an outside server such as
  LM Studio may not. Confirm the dGPU before any timed run.

## Python

- Python 3.13. **The dependencies live in that interpreter** (the one with `requirements.txt` installed) —
  a different Python on PATH will not have them.
- Present: `requests`, `cv2` (opencv-python), `numpy`, `PIL` (pillow), `openpyxl`, `httpx`,
  `huggingface_hub`. The project needs only what `requirements.txt` lists.
- The back-end deliberately uses `requests`, not the `openai` SDK — `requests` was already present
  and the API surface needed is one POST.
- **Every install needs explicit approval before running.** Do not `pip install` unprompted.

## Windows app

.NET 10 SDK, PyInstaller and 7-Zip, used by `tools/build_app.py`.

## LM Studio

Optional since v9.5.0: only for runs that use it as a remote server. Then its local server must be on.

- Base URL: `http://127.0.0.1:1234/v1` (OpenAI-compatible).
- The app's default ids for a remote server are V9's models: `qwen/qwen3-vl-4b` and `minicpm-v-4_5`.
- Context: 10K is set and is plenty. A stateless single-image read needs well under 2.5K.
- **JIT auto-load / auto-swap works** (verified with V9). With `judge_swap_mode = "auto"` LM Studio
  swaps models between the reader pass and the judge pass by itself; `"manual"` pauses the run and
  waits for a Continue.
- The back-end echo-checks the model id on every read, because LM Studio will happily serve a
  different loaded model than the one asked for and say nothing.

## Ports

- `1234` — LM Studio local server.

## Paths

Project root: the repo root. No absolute paths are
recorded here because this file is published.

Sibling directories under the repo root (read-only reference):
`archive/`, `lab-data/` and `lab-data-archive/` (footage, results, outputs, debug frames).

## Git

The repo root is the git root. `docs/changelog.md` records what changed.

## Known editor quirk

VS Code "opened file" events can invalidate a file's read-state mid-session, making an Edit or Write
error out. Re-read the file immediately before editing when that happens.
