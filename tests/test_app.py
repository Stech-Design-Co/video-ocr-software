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
        app._edited([["00:00.5", "", "", "", "", " "]], rv)
        self.assertEqual(rv["corr"], {})

    def test_gpu_check_and_remove_are_refused_during_a_scan(self):
        from unittest import mock
        with mock.patch.object(app, "_build_config"), mock.patch.object(app, "check_gpu", return_value="green") as check, \
                mock.patch.object(app.models, "delete") as delete, mock.patch.object(app.pipeline, "_SERVER") as server:
            with app._BUSY:
                self.assertEqual(app._check_gpu(), app._BUSY_MSG)
                self.assertEqual(app._model_delete("models", "qwen3.5-9b")[0], app._BUSY_MSG)
                self.assertIn(app._BUSY_MSG, list(app._run(["a.mp4"], [], ""))[-1][0])
            check.assert_not_called()
            delete.assert_not_called()
            server.stop.assert_not_called()
            self.assertEqual(app._check_gpu(), "green")
            server.stop.assert_called_once()
            self.assertIn("deleted", app._model_delete("models", "qwen3.5-9b")[0])
        self.assertFalse(app._BUSY.locked())

    def test_refresh_inputs_keeps_picks_that_still_exist(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            for n in ("a.mp4", "b.MOV", "notes.txt"):
                Path(d, n).write_bytes(b"")
            u = app._refresh_inputs(f'"{d}"', ["a.mp4", "gone.mp4"])  # pasted with quotes
            self.assertEqual(u["choices"], ["a.mp4", "b.MOV"])
            self.assertEqual(u["value"], ["a.mp4"])

    def test_window_address_carries_the_saved_theme(self):
        import launcher
        from unittest import mock
        with mock.patch("pathlib.Path.read_text", return_value='{"theme": "light"}'):
            self.assertTrue(launcher._app_url().endswith("/?__theme=light"))
        with mock.patch("pathlib.Path.read_text", side_effect=OSError):
            self.assertTrue(launcher._app_url().endswith("/?__theme=dark"))

    def test_pick_folder(self):
        from unittest import mock
        with mock.patch("tkinter.filedialog.askdirectory", return_value="C:/Lab/Videos"):
            self.assertEqual(app._pick_folder("old"), "C:\\Lab\\Videos")  # Windows separators
        with mock.patch("tkinter.filedialog.askdirectory", return_value=""):
            self.assertEqual(app._pick_folder("old"), "old")  # Cancel keeps the folder


if __name__ == "__main__":
    unittest.main()
