"""UI smoke test: the page builds, and no container hides with visible= (Gradio 6 bugs, see lessons.md)."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
import gradio as gr  # noqa: E402

import app  # noqa: E402


class TestApp(unittest.TestCase):
    def test_builds_and_containers_hide_with_the_off_class(self):
        demo = app.build_ui()
        boxes = [b for b in demo.blocks.values() if isinstance(b, (gr.Column, gr.Group, gr.Row, gr.Accordion))]
        self.assertTrue(boxes)
        self.assertEqual([b for b in boxes if b.visible is not True], [])
        hidden = [b for b in boxes if "off" in (b.elem_classes or [])]
        self.assertGreaterEqual(len(hidden), 3)  # Live, Review and Settings start hidden; only Scan shows

    def test_box(self):
        self.assertEqual(app._box(False, "empty")["elem_classes"], ["empty", "off"])
        self.assertEqual(app._box(True, "empty")["elem_classes"], ["empty"])

    def test_time_labels(self):
        self.assertEqual([app._mmss(t) for t in (0, 9, 9.5, 75, 61.333, 0.05)],
                         ["00:00", "00:09", "00:09.5", "01:15", "01:01.333", "00:00.05"])

    def test_edit_at_half_a_second_goes_to_its_own_frame(self):
        rv = {"rows": [{"t": t, "frame": Path(f"t{i:04d}.png")} for i, t in enumerate((0, 0.5, 1))], "corr": {}}
        app._edited([["00:00.5", "", "", "", "", "21.5"], ["00:01", "", "", "", "", None]], rv)
        self.assertEqual(rv["corr"], {"t0001.png": "21.5"})
        app._edited([[""] * 6], rv)  # what an empty table sends
        self.assertEqual(rv["corr"], {"t0001.png": "21.5"})
        app._edited([["00:00.5", "", "", "", "", " "]], rv)
        self.assertEqual(rv["corr"], {})

    def test_busy_is_said_not_raised(self):
        from unittest import mock
        busy = mock.Mock(side_effect=app.session.Busy)
        with mock.patch.object(app, "_build_config"), mock.patch.object(app, "SESSION", mock.Mock(
                start=busy, check_gpu=busy, remove_model=busy)):
            self.assertIn("is running", app._check_gpu())
            self.assertIn("is running", app._model_delete("models", "qwen3.5-9b")[0])
            self.assertIn("is running", list(app._run(["a.mp4"], [], ""))[-1][0])

    def test_every_setting_reaches_its_own_field(self):
        c = app._build_config("NNN.NN", True, False, False, False, False, True, 1, 99, 7, 2.5, "qwen3-vl-8b",
                              "qwen3.5-9b", 2, "first_frame", "contrast", "read it", True, "http://x/v1", "r-id", "j-id",
                              "key", "manual", "out", "mods", 768)
        v = c.validation
        self.assertEqual((c.format_mask, c.allow_negative, v.enabled, v.format_check, v.judge, v.temporal_check,
                          v.range_check, v.range_min, v.range_max, v.temporal_window, v.temporal_cutoff, c.local_reader),
                         ("NNN.NN", True, False, False, False, False, True, 1, 99, 7, 2.5, "qwen3-vl-8b"))
        self.assertEqual((c.local_judge, c.samples_per_second, c.sampling_method, c.filter_name, c.system_prompt,
                          c.backend, c.base_url, c.backend_model_id, c.judge_model_id, c.api_key, v.judge_swap_mode,
                          c.outputs_dir, c.models_dir, c.frame_long_side),
                         ("qwen3.5-9b", 2, "first_frame", "contrast", "read it", "endpoint", "http://x/v1", "r-id",
                          "j-id", "key", "manual", "out", "mods", 768))

    def test_run_streams_a_scan_to_the_page(self):
        from unittest import mock
        def start(vids, cfg, emit):
            for e in (("video", {"name": "a.mp4", "i": 1, "n": 1}), ("log", {"line": "sampling: 1 s"}),
                      ("reading", {"t": 0, "frame": "f", "read": "24.0", "conf": 0.99}),  # not shown on this page
                      ("progress", {"stage": "reading", "current": 2, "total": 4}), ("flagged", {"count": 1}),
                      ("video_done", {"sheet": "run/a.xlsx"}), ("done", {"failed": [{"name": "b.mp4", "message": "x"}]})):
                emit(*e)
        with mock.patch.object(app, "_build_config"), mock.patch.object(app, "SESSION", mock.Mock(start=start)), \
                mock.patch.object(app, "_live_rows", return_value=([["00:00", "24.0", "0.990", ""]], "0.99")):
            last = list(app._run(["a.mp4"], [], ""))[-1]
        self.assertIn("Done in", last[0])
        self.assertIn('Flagged<b class="fl">1', last[0])
        self.assertIn("b.mp4 could not be read.", last[0])
        self.assertEqual(last[2], "sampling: 1 s")

    def test_refresh_inputs_keeps_picks_that_still_exist(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for n in ("a.mp4", "b.MOV", "notes.txt"):
                Path(d, n).write_bytes(b"")
            u = app._refresh_inputs(f'"{d}"', ["a.mp4", "gone.mp4"])  # pasted with quotes
            self.assertEqual(u["choices"], ["a.mp4", "b.MOV"])
            self.assertEqual(u["value"], ["a.mp4"])

    def test_a_second_start_is_not_queued(self):
        # Gradio queues a repeated click by default and would run it after the first scan
        runs = [f for f in app.build_ui().fns.values() if f.fn is app._run]
        self.assertEqual([f.concurrency_limit for f in runs], [None])

    def test_window_address_carries_the_saved_theme(self):
        import launcher
        from unittest import mock
        with mock.patch("pathlib.Path.read_text", return_value='{"theme": "light"}'):
            self.assertTrue(launcher._app_url().endswith("/?__theme=light"))
        with mock.patch("pathlib.Path.read_text", side_effect=OSError):
            self.assertTrue(launcher._app_url().endswith("/?__theme=dark"))

    def test_pick_folder(self):
        from unittest import mock
        # plain functions: a Mock would keep the Tk window alive, and freeing it on another thread kills Python
        with mock.patch("tkinter.filedialog.askdirectory", lambda **k: "C:/Lab/Videos"):
            self.assertEqual(app._pick_folder("old"), "C:\\Lab\\Videos")  # Windows separators
        with mock.patch("tkinter.filedialog.askdirectory", lambda **k: ""):
            self.assertEqual(app._pick_folder("old"), "old")  # Cancel keeps the folder


if __name__ == "__main__":
    unittest.main()
