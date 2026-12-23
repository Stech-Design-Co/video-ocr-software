"""One scan at a time: events, cancel, judge swap, errors, and who may use the model server."""
import queue
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent / "modules"), str(HERE)]
import pipeline  # noqa: E402
import session  # noqa: E402
from test_pipeline import Fake, make_cut_video, make_video  # noqa: E402


class ConfigTest(unittest.TestCase):
    def test_names_types_and_unknown(self):
        cfg = session.config_from_dict({"samples_per_second": 2, "frame_long_side": "768", "validation.judge": 0,
                                        "validation.range_min": "", "validation.range_max": "30"})
        self.assertEqual((cfg.samples_per_second, cfg.frame_long_side, cfg.validation.judge,
                          cfg.validation.range_min, cfg.validation.range_max), (2.0, 768, False, None, 30.0))
        for bad in ("nope", "validation.nope", "filter_params.x", "validation"):
            with self.assertRaises(ValueError):
                session.config_from_dict({bad: 1})


class HealthTest(unittest.TestCase):
    def problems(self, listing="  CUDA0: a GPU\n", start=None, state="installed"):
        rows = [[m, state, 0] for m in ("qwen3.5-9b", "glm-4.6v-flash")]
        with mock.patch.object(session.runtime, "pick_backend", return_value=("server", []), side_effect=start), \
                mock.patch.object(session.subprocess, "run", return_value=mock.Mock(stdout=listing)), \
                mock.patch.object(session.models, "status", return_value=rows):
            return session.health("m", "qwen3.5-9b", "glm-4.6v-flash")

    def test_ready_and_each_problem(self):
        self.assertEqual(self.problems(), [])
        self.assertEqual(self.problems("Available devices:\n"), ["The model server found no GPU."])
        self.assertEqual(self.problems(start=RuntimeError("blocked")), ["The model server can't start: blocked"])
        self.assertEqual(self.problems(state="missing"), [f"{m} is not downloaded (Settings > Models)."
                                                          for m in ("qwen3.5-9b", "glm-4.6v-flash")])


class SessionTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)
        self.videos = [self.tmp / "a.mp4", self.tmp / "b.mp4"]
        for v in self.videos:
            make_video(v)
        self.cfg = session.config_from_dict({"outputs_dir": str(self.tmp / "out"), "backend": "endpoint"})
        self.engines = {"reader": Fake(), "judge": Fake()}
        self.engines["judge"].engine_name = "fake:judge"
        self.server = mock.Mock()
        for name, value in (("_nvidia_smi_query", mock.Mock(return_value=None)), ("_SERVER", self.server),
                            ("make_engine", lambda cfg, role: self.engines[role])):
            p = mock.patch.object(pipeline, name, value)
            p.start()
            self.addCleanup(p.stop)
        self.s = session.Session()
        self.q = queue.Queue()

    def start(self, on=lambda event, data: None):
        def emit(event, data):
            on(event, data)
            self.q.put((event, data))
        self.s.start(self.videos, self.cfg, emit)

    def finish(self):
        """All events up to and including the last one."""
        got = []
        while not got or got[-1][0] not in ("done", "cancelled", "error"):
            got.append(self.q.get(timeout=30))
        return got

    def test_events_of_a_full_scan(self):
        self.start()
        got = self.finish()
        self.assertEqual([d for e, d in got if e == "video"],
                         [{"name": "a.mp4", "i": 1, "n": 2}, {"name": "b.mp4", "i": 2, "n": 2}])
        self.assertEqual(len([e for e, _ in got if e == "flagged"]), 2)
        self.assertEqual({d["stage"] for e, d in got if e == "progress"}, {"sampling", "reading", "judging", "validating"})
        sheets = [Path(d["sheet"]) for e, d in got if e == "video_done"]
        self.assertTrue(len(sheets) == 2 and all(p.is_file() for p in sheets))
        self.assertEqual((got[-1], self.s.run), (("done", {"failed": []}), sheets[1].parent))
        # the flag count is per video: one "flagged" after each "video"
        self.assertEqual([e for e, _ in got if e in ("video", "flagged", "video_done")],
                         ["video", "flagged", "video_done"] * 2)
        log = [d["line"][10:] for e, d in got if e == "log"]
        self.assertIn("a.mp4 (1 of 2) started", log)
        self.assertIn("b.mp4 (2 of 2) started", log)
        self.assertIn("b.mp4 (2 of 2) started", (sheets[1].parent / "run.log").read_text(encoding="utf-8"))
        self.server.stop.assert_called_once()
        self.start()  # free again
        self.finish()

    def test_an_unreadable_video_is_skipped_and_listed(self):
        bad = self.tmp / "bad.mp4"
        bad.write_bytes(b"not a video")
        self.videos = [self.videos[0], bad, self.tmp / "gone.mp4", self.videos[1]]
        self.start()
        got = self.finish()
        failed = got[-1][1]["failed"]
        self.assertEqual((got[-1][0], [f["name"] for f in failed]), ("done", ["bad.mp4", "gone.mp4"]))
        self.assertEqual(failed[1]["message"], "Video not found: gone.mp4")
        self.assertEqual([d for e, d in got if e == "video_failed"], failed)
        self.assertEqual(len([e for e, _ in got if e == "video_done"]), 2)
        names = [e for e, d in got if e in ("video", "video_failed", "video_done")]
        self.assertEqual(names, ["video", "video_done", "video", "video_failed", "video", "video_failed",
                                 "video", "video_done"])
        self.assertTrue(any("gone.mp4 could not be read and was skipped" in d["line"] for e, d in got if e == "log"))

    def test_when_no_video_can_be_read_it_is_an_error(self):
        self.videos = [self.tmp / "gone.mp4"]
        self.start()
        self.assertEqual(self.finish()[-1],
                         ("error", {"message": f"FileNotFoundError: Video not found: {self.videos[0]}"}))
        self.videos = [self.tmp / "gone.mp4", self.tmp / "also.mp4"]
        self.start()
        self.assertEqual(self.finish()[-1],
                         ("error", {"message": "None of the 2 videos could be read: gone.mp4, also.mp4."}))
        self.assertIsNone(self.s.run)

    def test_cancel_after_a_failed_video_still_saves_and_run_stays_on_results(self):
        self.videos.insert(0, self.tmp / "gone.mp4")
        self.start(lambda e, d: self.s.cancel() if d.get("stage") == "reading" and d["current"] == 2 else None)
        self.assertEqual(self.finish()[-1], ("cancelled", {"partial": True}))
        partial = self.s.save_partial()
        self.assertEqual(self.s.run, partial.parent)
        self.start(lambda e, d: self.s.cancel() if e == "video" and d["i"] == 2 else None)  # nothing read
        self.finish()
        self.assertEqual(self.s.run, partial.parent)

    def test_cancel_counts_when_the_video_cannot_be_read(self):
        """Cancelled while a broken video was being opened: nothing else starts, and there is nothing to save."""
        for videos in ([self.tmp / "gone.mp4", self.videos[0]], [self.videos[0], self.tmp / "gone.mp4"], [self.tmp / "gone.mp4"]):
            with self.subTest(videos=[v.name for v in videos]):
                self.videos = videos
                self.start(lambda e, d: self.s.cancel() if e == "video" and d["name"] == "gone.mp4" else None)
                got = self.finish()
                self.assertEqual(got[-1], ("cancelled", {"partial": False}))
                self.assertEqual([d["name"] for e, d in got if e == "video"][-1], "gone.mp4")
                self.assertIsNone(self.s.save_partial())

    def test_the_warning_for_a_cut_video_comes_before_video_done(self):
        self.videos = [self.tmp / "cut.avi"]
        make_cut_video(self.videos[0])
        self.start()
        got = [e for e, _ in self.finish()]
        self.assertLess(got.index("flagged"), got.index("warning"))
        self.assertLess(got.index("warning"), got.index("video_done"))
        self.assertEqual(got[-1], "done")

    def test_loading_and_unloading(self):
        self.cfg.backend = "local"
        self.videos.pop()
        self.server.proc.poll.return_value = None

        def make(cfg, role):  # as make_engine does: the server now holds that model
            name = cfg.local_reader if role == "reader" else cfg.local_judge
            self.server.model = pipeline.model_files(cfg.models_dir, name)[0]
            return self.engines[role]

        with mock.patch.object(pipeline, "make_engine", make):
            self.start()
            got = self.finish()
        self.assertEqual([d for e, d in got if e == "loading"], [{"role": "reader", "model": "qwen3.5-9b"},
                                                                 {"role": "judge", "model": "glm-4.6v-flash"}])
        events = [e if e != "progress" else d["stage"] for e, d in got]
        self.assertLess(events.index("loading"), events.index("sampling"))
        self.assertEqual(got[-2][1]["line"][10:], "Unloading second opinion: glm-4.6v-flash")
        self.assertTrue((self.s.run / "run.log").read_text(encoding="utf-8").endswith(got[-2][1]["line"] + "\n"))

    def test_cancel_drops_the_waiting_videos_and_can_save(self):
        self.start(lambda e, d: self.s.cancel() if d.get("stage") == "reading" and d["current"] == 2 else None)
        got = self.finish()
        self.assertEqual(got[-1], ("cancelled", {"partial": True}))
        self.assertEqual([d["name"] for e, d in got if e == "video"], ["a.mp4"])
        path = self.s.save_partial()
        self.assertTrue(path.name.endswith("_PARTIAL.xlsx") and path.is_file())
        self.assertIsNone(self.s.save_partial())  # once

    def test_a_partial_that_could_not_be_saved_is_kept(self):
        self.start(lambda e, d: self.s.cancel() if d.get("stage") == "reading" else None)
        self.finish()
        with mock.patch.object(pipeline, "write_excel", side_effect=PermissionError("read-only")):
            with self.assertRaises(PermissionError):
                self.s.save_partial()
        self.assertTrue(self.s.save_partial().is_file())

    def test_an_output_folder_that_cannot_be_written_stops_before_the_model_loads(self):
        (self.tmp / "file").write_text("")
        self.cfg.outputs_dir = str(self.tmp / "file" / "out")
        with mock.patch.object(pipeline, "make_engine") as load:
            self.start()
            self.assertIn("Can't write to the output folder", self.finish()[-1][1]["message"])
            load.assert_not_called()

    def test_the_api_key_is_never_written(self):
        self.cfg.api_key = "sk-secret"
        self.videos.pop()
        self.start()
        self.assertNotIn("sk-secret", str(self.finish()))
        for p in (self.tmp / "out").rglob("*"):
            self.assertFalse(p.is_file() and b"sk-secret" in p.read_bytes(), p)

    def test_manual_swap_waits_for_resume(self):
        self.cfg.validation.judge_swap_mode = "manual"
        self.videos.pop()
        waiting = threading.Event()
        self.start(lambda e, d: waiting.set() if e == "waiting_swap" else None)
        self.assertTrue(waiting.wait(30))
        self.assertEqual(self.engines["judge"].calls, 0)
        self.s.resume()
        self.assertEqual(self.finish()[-1][0], "done")
        self.assertEqual(self.engines["judge"].calls, 4)

    def test_cancel_at_the_swap_never_asks_for_the_judge(self):
        self.cfg.validation.judge_swap_mode = "manual"
        self.engines["judge"].verify_model_available = mock.Mock(side_effect=RuntimeError("not loaded"))
        waiting = threading.Event()
        self.start(lambda e, d: waiting.set() if e == "waiting_swap" else None)
        self.assertTrue(waiting.wait(30))
        self.s.cancel()
        self.assertEqual(self.finish()[-1], ("cancelled", {"partial": True}))
        self.assertTrue(self.s.save_partial().is_file())

    def test_error_ends_the_scan_and_frees_the_server(self):
        self.engines["reader"] = Fake(die_after=1)
        self.start()
        got = self.finish()
        self.assertEqual(got[-1], ("error", {"message": "RuntimeError: killed"}))
        self.assertEqual(got[-2][1]["line"][10:], "Error: RuntimeError: killed")
        self.assertEqual([d["name"] for e, d in got if e == "video"], ["a.mp4"])  # the queue stops
        log = next((self.tmp / "out").glob("a_*/run.log")).read_text(encoding="utf-8")
        self.assertTrue("Traceback" in log and "Error: RuntimeError: killed" in log, log)
        self.server.stop.assert_called_once()

    def test_the_last_event_comes_even_if_the_server_will_not_stop(self):
        self.server.stop.side_effect = OSError("stuck")
        with mock.patch("threading.excepthook"):  # the worker thread reports it on stderr
            self.start()
            self.assertEqual(self.finish()[-1][0], "done")
        self.server.stop.side_effect = None
        self.start()  # and the session is free again
        self.assertEqual(self.finish()[-1][0], "done")

    def test_everything_else_is_refused_during_a_scan(self):
        hold, reading = threading.Event(), threading.Event()

        def on(event, data):
            if data.get("stage") == "reading":
                reading.set()
                hold.wait(30)

        with mock.patch.object(session.models, "delete") as delete, \
                mock.patch.object(pipeline, "check_gpu", return_value="green") as check:
            self.start(on)
            self.assertTrue(reading.wait(30))
            for use in (lambda: self.s.check_gpu(self.cfg), lambda: self.s.remove_model("m", "qwen3.5-9b"),
                        lambda: self.s.start(self.videos, self.cfg, print)):
                with self.assertRaises(session.Busy):
                    use()
            check.assert_not_called()
            delete.assert_not_called()
            self.server.stop.assert_not_called()
            hold.set()
            self.finish()
            self.assertEqual(self.s.check_gpu(self.cfg), "green")
            self.assertEqual(self.server.stop.call_count, 2)  # after the scan, and after the check
            self.s.remove_model("m", "qwen3.5-9b")
            delete.assert_called_once()


if __name__ == "__main__":
    unittest.main()
