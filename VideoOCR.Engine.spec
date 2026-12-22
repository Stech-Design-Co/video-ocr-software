# The engine behind the Windows app (modules/host.py), without Gradio. tools/build_app.py runs this.
# Output: <distpath>/engine/VideoOCR.Engine.exe, with runtime/ (llama-server) beside it. Models stay outside.
import shutil
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

datas, binaries, hidden = collect_all("huggingface_hub")  # imported lazily by models.download

a = Analysis(
    ["modules/host.py"],
    pathex=["modules"],
    datas=datas,
    binaries=binaries,
    hiddenimports=hidden,
    # the web page is not used here; the rest as in VideoOCR.spec
    excludes=["gradio", "gradio_client", "tkinter", "matplotlib", "torch", "torchvision", "torchaudio", "paddle",
              "paddleocr", "transformers", "tensorboard", "tensorflow", "cupy", "cupyx", "cupy_backends"],
)
pyz = PYZ(a.pure)
# console=True: without one, PyInstaller gives the program no stdin and stdout. The app starts it hidden.
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="VideoOCR.Engine", console=True)
COLLECT(exe, a.binaries, a.datas, name="engine")

out = Path(DISTPATH) / "engine" / "runtime"
shutil.rmtree(out, ignore_errors=True)
shutil.copytree("runtime", out, ignore=shutil.ignore_patterns("_zips"))
