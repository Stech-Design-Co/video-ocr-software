# PyInstaller onedir build: python -m PyInstaller VideoOCR.spec --noconfirm
# Output: dist/VideoOCR/VideoOCR.exe, with runtime/ (llama-server) beside it. Models stay outside.
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

datas, binaries, hidden = [], [], []
for pkg in ("gradio", "gradio_client", "safehttpx", "groovy", "huggingface_hub"):  # hub: imported lazily by models.download
    d, b, h = collect_all(pkg)
    datas += d; binaries += b; hidden += h
# Gradio's demo videos, pictures and tables: not used, and a release holds no media at all
datas = [d for d in datas if not {"media_assets", "test_data"} & set(Path(d[1]).parts) or d[0].endswith(".py")]

a = Analysis(
    ["modules/launcher.py"],
    pathex=["modules"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    # bench-only or unused; torch/paddle/transformers get pulled in by optional imports (+3.6 GB);
    # cupy drags in 1.3 GB of CUDA DLLs (llama-server ships its own)
    excludes=["matplotlib", "torch", "torchvision", "torchaudio", "paddle",
              "paddleocr", "transformers", "tensorboard", "tensorflow",
              "cupy", "cupyx", "cupy_backends"],
    module_collection_mode={"gradio": "py"},  # gradio reads its own source at runtime
)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VideoOCR", console=False)  # no terminal; launcher.py logs instead
COLLECT(exe, a.binaries, a.datas, name="VideoOCR")

out = Path(DISTPATH) / "VideoOCR" / "runtime"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree("runtime", out, ignore=shutil.ignore_patterns("_zips"))
