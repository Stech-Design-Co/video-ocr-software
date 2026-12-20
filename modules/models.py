"""models - the model manager: list, download and delete the local models in the chosen folder.

Downloads come from the pinned Hugging Face commits in config.MODEL_SOURCES, so a re-download
gets the exact files the bench calibrated. Delete removes only that model's own files (and the
download cache Hugging Face keeps beside them), never anything else in the folder.
"""
from __future__ import annotations

import shutil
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


def download(models_dir: str | Path, name: str) -> None:
    """Fetch the model's weights and vision projector. Resumes a partial download."""
    from huggingface_hub import hf_hub_download  # heavy import, only when downloading
    repo, revision = MODEL_SOURCES[name]
    folder = model_folder(models_dir, name)
    for f in LOCAL_MODELS[name][1:]:
        hf_hub_download(repo, f, revision=revision, local_dir=folder)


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
