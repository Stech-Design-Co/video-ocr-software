"""Runtime manager against a fake llama-server (tests/fixtures/fake_llama_server.py)."""
import subprocess
import sys
import tempfile
import textwrap
import time
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "modules"))
from engine import ChatEngine  # noqa: E402
from runtime import LlamaServer, vulkan_device_args  # noqa: E402

FAKE = [sys.executable, str(HERE / "fixtures" / "fake_llama_server.py")]


def alive(pid: int) -> bool:
    out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True).stdout
    return str(pid) in out


class RuntimeTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.files = {}
        for name in ("a.gguf", "b.gguf", "crash.gguf", "mmproj.gguf"):
            (self.tmp / name).write_bytes(b"x")
        self.srv = LlamaServer(self.tmp / "logs", cmd=FAKE, ready_timeout=20)

    def tearDown(self):
        self.srv.stop()

    def test_start_serves_alias_and_swap_stops_the_old_one(self):
        url = self.srv.start(self.tmp / "a.gguf", self.tmp / "mmproj.gguf", "reader")
        ChatEngine(url, "reader", "p").verify_model_available()
        first = self.srv.proc
        self.assertEqual(self.srv.start(self.tmp / "a.gguf", self.tmp / "mmproj.gguf", "reader"), url)  # no restart
        self.srv.start(self.tmp / "b.gguf", self.tmp / "mmproj.gguf", "judge")
        self.assertIsNotNone(first.poll())  # old server gone before the judge loads
        ChatEngine(self.srv.base_url, "judge", "p").verify_model_available()

    def test_stop_leaves_no_process(self):
        self.srv.start(self.tmp / "a.gguf", self.tmp / "mmproj.gguf", "reader")
        pid = self.srv.proc.pid
        self.srv.stop()
        self.assertFalse(alive(pid))

    def test_crash_while_loading_is_reported(self):
        with self.assertRaisesRegex(RuntimeError, "exited while loading crash.gguf"):
            self.srv.start(self.tmp / "crash.gguf", self.tmp / "mmproj.gguf", "x")

    def test_a_full_gpu_is_said_plainly(self):
        (self.tmp / "oom.gguf").write_bytes(b"x")
        with self.assertRaisesRegex(RuntimeError, "Not enough free video memory to load oom.gguf"):
            self.srv.start(self.tmp / "oom.gguf", self.tmp / "mmproj.gguf", "x")

    def test_missing_model_file(self):
        with self.assertRaises(FileNotFoundError):
            self.srv.start(self.tmp / "nope.gguf", self.tmp / "mmproj.gguf", "x")

    def test_server_dies_when_the_app_is_killed(self):
        # a parent that starts the server and then dies hard (no atexit, no cleanup)
        script = textwrap.dedent(f"""
            import os, sys
            sys.path.insert(0, {str(HERE.parent / "modules")!r})
            from pathlib import Path
            from runtime import LlamaServer
            s = LlamaServer(Path({str(self.tmp / "logs2")!r}), cmd={FAKE!r}, ready_timeout=20)
            s.start(Path({str(self.tmp / "a.gguf")!r}), Path({str(self.tmp / "mmproj.gguf")!r}), "r")
            print(s.proc.pid, flush=True)
            os._exit(1)
        """)
        out = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=60)
        pid = int(out.stdout.split()[0])
        for _ in range(20):
            if not alive(pid):
                break
            time.sleep(0.25)
        self.assertFalse(alive(pid))

    def test_make_engine_local_swaps_reader_to_judge(self):
        import pipeline
        from config import LOCAL_MODELS, Config
        cfg = Config()
        cfg.models_dir = str(self.tmp)
        for name in (cfg.local_reader, cfg.local_judge):
            folder, w, mm = LOCAL_MODELS[name]
            (self.tmp / folder).mkdir(exist_ok=True)
            for f in (w, mm):
                (self.tmp / folder / f).write_bytes(b"x")
        pipeline._SERVER = self.srv
        try:
            reader = pipeline.make_engine(cfg, "reader")
            self.assertEqual((reader.model_id, reader.structured), (cfg.local_reader, "grammar"))
            reader.verify_model_available()
            judge = pipeline.make_engine(cfg, "judge")
            judge.verify_model_available()
            self.assertEqual(self.srv.model.parent.name, LOCAL_MODELS[cfg.local_judge][0])
        finally:
            pipeline._SERVER = None

    def test_vulkan_picks_the_discrete_gpu(self):
        listing = ("Available devices:\n"
                   "  Vulkan0: Intel(R) Arc(TM) 140T GPU (16GB) (18347 MiB, 17579 MiB free)\n"
                   "  Vulkan1: NVIDIA GeForce RTX 5070 Ti Laptop GPU (11944 MiB, 8866 MiB free)\n")
        self.assertEqual(vulkan_device_args(listing), ["--device", "Vulkan1"])
        self.assertEqual(vulkan_device_args("Available devices:\n  Vulkan0: Intel(R) UHD\n"), [])


if __name__ == "__main__":
    unittest.main()
