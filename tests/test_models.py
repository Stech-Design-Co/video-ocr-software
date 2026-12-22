"""Model manager: status, download (faked), delete that spares other files."""
import os
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
import models  # noqa: E402
from config import LOCAL_MODELS, MODEL_SOURCES  # noqa: E402

NAME = "qwen3.5-9b"


class ModelManagerTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())

    def test_every_local_model_has_a_source(self):
        self.assertEqual(set(LOCAL_MODELS), set(MODEL_SOURCES))

    def test_status_missing_partial_installed(self):
        state = lambda: {r[0]: r[1] for r in models.status(self.dir)}[NAME]
        self.assertEqual(state(), "missing")
        weights, mmproj = models.model_files(self.dir, NAME)
        weights.parent.mkdir(parents=True)
        weights.write_bytes(b"x" * 10)
        self.assertEqual(state(), "partial")
        mmproj.write_bytes(b"x")
        self.assertEqual(state(), "installed")

    def test_download_uses_pinned_commit_into_model_folder(self):
        calls = []
        fake = types.ModuleType("huggingface_hub")
        fake.hf_hub_download = lambda repo, f, revision, local_dir: calls.append((repo, f, revision, local_dir))
        sys.modules["huggingface_hub"] = fake
        try:
            models.download(self.dir, NAME)
        finally:
            del sys.modules["huggingface_hub"]
        repo, rev = MODEL_SOURCES[NAME]
        folder = models.model_folder(self.dir, NAME)
        self.assertEqual(calls, [(repo, f, rev, folder) for f in LOCAL_MODELS[NAME][1:]])

    def test_a_killed_download_carries_on_where_it_stopped(self):
        """The real download code against a small local stand-in for Hugging Face: killed halfway, then run again."""
        data, asked, stall = os.urandom(25_000_000), [], threading.Event()

        class Hub(BaseHTTPRequestHandler):
            def do_HEAD(self, start=0):
                self.send_response(206 if start else 200)
                self.send_header("ETag", '"abc123"')
                self.send_header("X-Repo-Commit", "c" * 40)
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(len(data) - start))
                if start:
                    self.send_header("Content-Range", f"bytes {start}-{len(data) - 1}/{len(data)}")
                self.end_headers()

            def do_GET(self):
                start = int((self.headers.get("Range") or "bytes=0-")[6:].split("-")[0])
                asked.append(start)
                self.do_HEAD(start)
                if len(asked) == 1:
                    self.wfile.write(data[:12_000_000])
                    stall.wait(30)
                else:
                    self.wfile.write(data[start:])

            def log_message(self, *a):
                pass

        hub = ThreadingHTTPServer(("127.0.0.1", 0), Hub)
        self.addCleanup(hub.server_close)
        self.addCleanup(hub.shutdown)
        threading.Thread(target=hub.serve_forever, daemon=True).start()
        env = {**os.environ, "HF_ENDPOINT": f"http://127.0.0.1:{hub.server_port}", "HF_HUB_DISABLE_XET": "1",
               "HF_HUB_DOWNLOAD_TIMEOUT": "60"}
        run = [sys.executable, "-c", "import sys; sys.path.insert(0, sys.argv[1]); import models; "
               "models.download(sys.argv[2], sys.argv[3], print)", str(Path(models.__file__).parent), str(self.dir), NAME]
        first = subprocess.Popen(run, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        folder = models.model_folder(self.dir, NAME)
        end = time.monotonic() + 15
        while models._on_disk(folder) < 10_000_000 and time.monotonic() < end:
            time.sleep(0.05)
        first.kill()
        first.wait()
        stall.set()
        half = models._on_disk(folder)
        self.assertGreaterEqual(half, 10_000_000)
        self.assertEqual({r[0]: r[1] for r in models.status(self.dir)}[NAME], "missing")
        again = subprocess.run(run, env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(again.returncode, 0, again.stderr[-2000:])
        self.assertEqual(asked[:2], [0, half])  # the rest only
        self.assertEqual([p.read_bytes() == data for p in models.model_files(self.dir, NAME)], [True, True])

    def test_delete_spares_other_files(self):
        weights, mmproj = models.model_files(self.dir, NAME)
        (weights.parent / ".cache" / "huggingface").mkdir(parents=True)
        weights.write_bytes(b"x"); mmproj.write_bytes(b"x")
        mine = weights.parent / "notes.txt"
        mine.write_text("keep me")
        models.delete(self.dir, NAME)
        self.assertFalse(weights.exists() or mmproj.exists() or (weights.parent / ".cache").exists())
        self.assertTrue(mine.exists())
        mine.unlink()
        models.delete(self.dir, NAME)  # nothing left: the folder goes too, and a second delete is harmless
        self.assertFalse(weights.parent.exists())


if __name__ == "__main__":
    unittest.main()
