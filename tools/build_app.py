"""Builds the Windows app: python tools/build_app.py OUT. Makes OUT/VideoOCR (VideoOCR.exe, its .NET and WinUI
files, and engine/) and OUT/VideoOCR-v<version>-windows-x64.zip. OUT must not hold a VideoOCR folder yet: an old
one may contain someone's settings and results. Needs the .NET 10 SDK, PyInstaller and 7-Zip."""
import re
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
PROJECT = REPO / "app" / "VideoOCR.App" / "VideoOCR.App.csproj"


def run(*cmd):
    print(">", *cmd, flush=True)
    subprocess.run([str(c) for c in cmd], cwd=REPO, check=True, creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS)


def main():
    out = Path(sys.argv[1]).resolve()
    app = out / "VideoOCR"
    if app.exists():
        sys.exit(f"{app} exists. Choose an empty folder.")
    zipper = shutil.which("7z") or Path("C:/Program Files/7-Zip/7z.exe")
    version = re.search(r"<Version>(.+?)</Version>", PROJECT.read_text(encoding="utf-8"))[1]
    # build, not publish: publish leaves out the compiled pages, and the window can't open without them
    run("dotnet", "build", PROJECT, "-c", "Release", "-o", app, "-nologo")
    run(sys.executable, "-m", "PyInstaller", "VideoOCR.Engine.spec", "--noconfirm", "--distpath", app, "--workpath", out / "build")
    # zipped before it ever runs, so no settings, logs or results can be inside
    archive = out / f"VideoOCR-v{version}-windows-x64.zip"
    run(zipper, "a", "-tzip", "-mx=9", "-mmt=4", "-bso0", "-bsp0", archive, app)
    print(archive, archive.stat().st_size)


if __name__ == "__main__":
    main()
