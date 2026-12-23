"""The engine host, driven as the app drives it: a child process, JSON lines both ways, fake models."""
import json
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "modules"), str(HERE)]
from test_pipeline import make_video  # noqa: E402


class HostTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.out = str(self.tmp / "out")
        self.video = self.tmp / "clip é#1.mp4"
        make_video(self.tmp / "clip.mp4")  # OpenCV's writer can't take the odd name itself
        (self.tmp / "clip.mp4").rename(self.video)
        self.err = open(self.tmp / "err.log", "w+", encoding="utf-8")
        self.addCleanup(self.err.close)
        self.p = subprocess.Popen([sys.executable, str(HERE / "fixtures" / "fake_host.py")], stdin=subprocess.PIPE,
                                  stdout=subprocess.PIPE, stderr=self.err, encoding="utf-8")
        self.addCleanup(self.close)
        self.events, self.replies, self.n = queue.Queue(), queue.Queue(), 0
        self.reader = threading.Thread(target=self.read, daemon=True)
        self.reader.start()

    def close(self):
        if not self.p.stdin.closed:
            self.p.stdin.close()
        self.p.wait(10)
        self.reader.join(10)
        self.p.stdout.close()

    def read(self):
        for line in self.p.stdout:
            m = json.loads(line)  # a stray print would fail here
            (self.events if "event" in m else self.replies).put(m)

    def ask(self, cmd, **kw):
        self.n += 1
        self.p.stdin.write(json.dumps({"id": self.n, "cmd": cmd, **kw}, ensure_ascii=False) + "\n")
        self.p.stdin.flush()
        r = self.replies.get(timeout=30)
        self.assertEqual(r["id"], self.n)
        return r

    def until(self, *names):
        """Events up to and including the first one named."""
        got = []
        while not got or got[-1]["event"] not in names:
            got.append(self.events.get(timeout=30))
        return got

    def scan(self, slow=0, **config):
        return self.ask("scan.start", videos=[str(self.video)], config={
            "outputs_dir": self.out, "models_dir": str(self.tmp), "backend": "endpoint",
            "system_prompt": f"slow={slow}", **config})

    END = ("scan.done", "scan.cancelled", "scan.error")

    def test_hello(self):
        r = self.ask("hello", protocol=1)
        self.assertEqual((r["ok"], r["protocol"], r["defaults"]["format_mask"], r["defaults"]["validation.judge"]),
                         (True, 1, "NN.N", True))
        self.assertFalse(self.ask("hello", protocol=99)["ok"])

    def test_full_scan_then_review(self):
        self.assertTrue(self.scan()["ok"])
        got = self.until(*self.END)
        self.assertEqual(got[-1]["event"], "scan.done", got[-1])
        readings = [e for e in got if e["event"] == "scan.reading"]
        self.assertEqual([e["t"] for e in readings], [0, 1, 2, 3])
        self.assertEqual(set(readings[0]), {"event", "t", "frame", "read", "conf"})
        video = next(e for e in got if e["event"] == "scan.video")
        self.assertEqual((video["name"], video["i"], video["n"]), (self.video.name, 1, 1))
        run = self.ask("runs.list", outputs_dir=self.out)["runs"][0]
        rows = self.ask("runs.load", run=run["path"])["rows"]
        self.assertEqual([r["t"] for r in rows], [0, 1, 2, 3])
        self.assertEqual([r["read"] for r in rows], [e["read"] for e in readings])
        self.assertTrue(self.ask("runs.save_corrections", run=run["path"], corrections={"t0001.png": "21.5"})["ok"])
        self.assertEqual([r["corr"] for r in self.ask("runs.load", run=run["path"])["rows"]], ["", "21.5", "", ""])

    def test_loading_and_a_skipped_video_reach_the_window(self):
        """The local backend with fake models, as the window tests drive it: no server to ask what is loaded."""
        self.assertTrue(self.ask("scan.start", videos=[str(self.tmp / "gone.mp4"), str(self.video)], config={
            "outputs_dir": self.out, "models_dir": str(self.tmp), "backend": "local"})["ok"])
        got = self.until(*self.END)
        self.assertEqual([e["role"] for e in got if e["event"] == "scan.loading"], ["reader", "reader", "judge"])
        skipped = next(e for e in got if e["event"] == "scan.video_failed")
        self.assertEqual(skipped["name"], "gone.mp4")
        self.assertEqual(got[-1], {"event": "scan.done", "failed": [{k: skipped[k] for k in ("name", "message")}]})

    def test_open_a_run_from_anywhere(self):
        """A run moved elsewhere, at a path over Windows' usual 260 characters; opening it writes nothing."""
        self.assertTrue(self.scan()["ok"])
        self.until(*self.END)
        run = Path(self.ask("runs.list", outputs_dir=self.out)["runs"][0]["path"])
        far = Path("\\\\?\\" + str(self.tmp / ("é° [1] " + "x" * 90) / ("y" * 100)))
        far.mkdir(parents=True)
        shutil.move(run, far / run.name)
        (far / run.name / "all_frames" / "t0002.png").unlink()
        before = sorted((str(p), p.stat().st_mtime_ns) for p in far.rglob("*"))
        for folder in (far, far / run.name):  # as picked: without the long form
            got = self.ask("runs.open", folder=str(folder)[4:])
            self.assertEqual([r["name"] for r in got["runs"]], [run.name], got)
        loaded = self.ask("runs.load", run=got["runs"][0]["path"])
        self.assertEqual((len(loaded["rows"]), loaded["missing"]), (4, 1))
        self.assertTrue(Path(loaded["rows"][0]["frame"]).is_file())
        self.assertEqual(sorted((str(p), p.stat().st_mtime_ns) for p in far.rglob("*")), before)
        self.assertTrue(self.ask("runs.save_corrections", run=got["runs"][0]["path"], corrections={"t0001.png": "21.5"})["ok"])
        self.assertEqual(self.ask("runs.load", run=got["runs"][0]["path"])["rows"][1]["corr"], "21.5")
        self.assertEqual(self.ask("runs.open", folder=str(self.tmp / "gone"))["error"][:15], "The folder gone")

    def test_the_gpu_answer_has_no_emoji(self):
        r = self.ask("gpu.check", config={"outputs_dir": self.out, "models_dir": str(self.tmp)})
        self.assertEqual((r["ok"], r["good"]), (True, False))
        self.assertTrue(r["verdict"].startswith("nvidia-smi unavailable"), r)

    def test_busy_cancel_and_save_partial(self):
        self.assertTrue(self.scan(slow=0.3)["ok"])
        self.until("scan.reading")
        cfg = {"outputs_dir": self.out, "models_dir": str(self.tmp)}
        for r in (self.scan(), self.ask("gpu.check", config=cfg),
                  self.ask("models.delete", models_dir=str(self.tmp), model="qwen3.5-9b")):
            self.assertEqual((r["ok"], r.get("busy")), (False, True))
        self.assertTrue(self.ask("runs.list", outputs_dir=self.out)["ok"])  # Review works during a scan
        self.assertTrue(self.ask("scan.cancel")["ok"])
        self.assertEqual(self.until(*self.END)[-1], {"event": "scan.cancelled", "partial": True})
        sheet = self.ask("scan.save_partial")["sheet"]
        self.assertTrue(sheet.endswith("_PARTIAL.xlsx") and Path(sheet).is_file())
        self.assertIsNone(self.ask("scan.save_partial")["sheet"])

    def test_manual_swap(self):
        self.assertTrue(self.scan(**{"validation.judge_swap_mode": "manual"})["ok"])
        self.until("scan.waiting_swap")
        self.assertTrue(self.ask("scan.continue")["ok"])
        self.assertEqual(self.until(*self.END)[-1]["event"], "scan.done")

    def test_bad_input_is_answered(self):
        self.assertIn("full path", self.ask("runs.list", outputs_dir="Outputs")["error"])
        self.assertIn("Unknown command", self.ask("nope")["error"])
        self.assertIn("Unknown setting", self.scan(nope=1)["error"])
        self.video.unlink()
        self.assertTrue(self.scan()["ok"])
        self.assertIn("Video not found", self.until(*self.END)[-1]["message"])
        self.p.stdin.write("not json\n")
        self.p.stdin.flush()
        self.assertFalse(self.replies.get(timeout=10)["ok"])

    def test_health_and_models(self):
        r = self.ask("health", models_dir=str(self.tmp), reader="qwen3.5-9b", judge="glm-4.6v-flash")
        self.assertTrue(r["ok"])
        self.assertTrue(any("qwen3.5-9b is not downloaded" in p for p in r["problems"]))
        r = self.ask("models.download", models_dir=str(self.tmp), model="qwen3.5-9b")
        self.assertTrue(r["ok"], r)
        self.assertEqual(self.events.get(timeout=5), {"event": "models.progress", "model": "qwen3.5-9b", "done": 0, "total": 10e9})

    def test_stray_prints_do_not_reach_the_channel(self):
        self.assertTrue(self.scan()["ok"])  # the fake reader prints on every read
        self.until(*self.END)
        self.close()
        self.err.seek(0)
        text = self.err.read()
        self.assertIn("stray print", text)
        self.assertIn("stray from a child", text)

    def test_exits_when_stdin_closes_mid_scan(self):
        self.assertTrue(self.scan(slow=5)["ok"])
        self.until("scan.video")
        self.p.stdin.close()
        self.p.wait(10)

    def test_shutdown(self):
        self.assertTrue(self.ask("shutdown")["ok"])
        self.assertEqual(self.p.wait(10), 0)


if __name__ == "__main__":
    unittest.main()
