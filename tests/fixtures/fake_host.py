"""host.py with fake models, for tests: no GPU, no network. A prompt of "slow=N" makes each read take N s.
Every command it gets is copied to stderr, so the app's engine.log shows what the window sent."""
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent / "modules"), str(HERE.parent)]
import host  # noqa: E402  (first: it takes stdout before anything can print)
import pipeline  # noqa: E402
from test_pipeline import Fake  # noqa: E402


class Noisy(Fake):
    delay = 0.0

    def read(self, image):
        print("stray print")
        if not self.calls:
            subprocess.run([sys.executable, "-c", "print('stray from a child')"])
        time.sleep(self.delay)
        return super().read(image)


def make_engine(cfg, role):
    e = Noisy()
    e.engine_name = f"fake:{role}"
    if cfg.system_prompt.startswith("slow="):
        e.delay = float(cfg.system_prompt[5:])
    return e


pipeline.make_engine = make_engine
pipeline._nvidia_smi_query = lambda: None


def download(folder, name, progress):
    for done in range(0, 11):
        progress(done * 1e9, 10e9)
        time.sleep(float(os.environ.get("FAKE_DOWNLOAD_STEP", 0.1)))


def slow_rows(run, load=host.uistate.run_rows):
    time.sleep(float(os.environ.get("FAKE_LOAD_TIME", 0)))
    return load(run)


def heard(lines):
    for line in lines:
        print("COMMAND " + line.strip(), file=sys.stderr, flush=True)
        yield line


host.models.download = download
host.uistate.run_rows = slow_rows
host._IN = heard(host._IN)
host.main()
