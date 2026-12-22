"""models - the model manager: list, download and delete the local models in the chosen folder.

Downloads come from the pinned Hugging Face commits in config.MODEL_SOURCES, so a re-download
gets the exact files the bench calibrated. Delete removes only that model's own files (and the
download cache Hugging Face keeps beside them), never anything else in the folder.
"""
from __future__ import annotations

import shutil
import threading
from pathlib import Path

from config import LOCAL_MODELS, MODEL_SOURCES
from runtime import APP_ROOT


def model_folder(models_dir: str | Path, name: str) -> Path:
    """The folder holding model `name`; a relative models_dir resolves against the app folder."""
    d = Path(models_dir)
    return (d if d.is_absolute() else APP_ROOT / d) / LOCAL_MODELS[name][0]


def model_files(models_dir: str | Path, name: str) -> list[Path]:
    folder = model_folder(models_dir, name)
    return [folder / f for f in LOCAL_MODELS[name][1:]]


def status(models_dir: str | Path) -> list[list]:
    """One row per model: name, state (installed / partial / missing), size on disk in GB."""
    rows = []
    for name in LOCAL_MODELS:
        have = [p for p in model_files(models_dir, name) if p.is_file()]
        state = "installed" if len(have) == len(LOCAL_MODELS[name]) - 1 else "partial" if have else "missing"
        rows.append([name, state, round(sum(p.stat().st_size for p in have) / 1e9, 1)])
    return rows


def _on_disk(folder: Path) -> int:
    """Bytes of the model so far: finished files, and the unfinished ones Hugging Face keeps in .cache."""
    return sum(p.stat().st_size for pattern in ("*.gguf", ".cache/**/*.incomplete") for p in folder.glob(pattern)
               if p.is_file())


def download(models_dir: str | Path, name: str, progress=None) -> None:
    """Fetch the model's weights and vision projector. Resumes a partial download. `progress(done, total)`,
    if given, is called about once a second with bytes."""
    from huggingface_hub import hf_hub_download  # heavy import, only when downloading
    repo, revision = MODEL_SOURCES[name]
    folder = model_folder(models_dir, name)
    done = threading.Event()
    watcher = None
    if progress is not None:
        from huggingface_hub import get_hf_file_metadata, hf_hub_url
        total = sum(get_hf_file_metadata(hf_hub_url(repo, f, revision=revision)).size for f in LOCAL_MODELS[name][1:])

        def watch() -> None:
            while not done.wait(1):
                try:
                    progress(min(_on_disk(folder), total), total)
                except OSError:  # a finished file was renamed while it was being measured
                    pass

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
    try:
        for f in LOCAL_MODELS[name][1:]:
            hf_hub_download(repo, f, revision=revision, local_dir=folder)
    finally:
        done.set()
        if watcher is not None:
            watcher.join()
    if progress is not None:
        progress(total, total)


def delete(models_dir: str | Path, name: str) -> None:
    """Remove the model's own files; the folder too if nothing else is left in it."""
    folder = model_folder(models_dir, name)
    for p in model_files(models_dir, name):
        p.unlink(missing_ok=True)
    cache = folder / ".cache"  # Hugging Face's download bookkeeping for this folder
    if cache.is_dir():
        shutil.rmtree(cache)
    if folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
