"""Pipeline: run folders, read cache and resume, Excel output, run.log (fake engine, synthetic video)."""
import re
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

import cv2
import numpy as np
from openpyxl import load_workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
from config import Config  # noqa: E402
from engine import ReadResult  # noqa: E402
import pipeline  # noqa: E402


class Fake:
    """Reads a value from the frame's mean brightness; counts calls; can die after N reads."""
    engine_name = "fake:m"

    def __init__(self, die_after=None, conf=0.99):
        self.calls, self.die_after, self.conf = 0, die_after, conf

    def read(self, image):
        if self.die_after is not None and self.calls >= self.die_after:
            raise RuntimeError("killed")
        self.calls += 1
        v = int(cv2.imdecode(np.fromfile(image, np.uint8), cv2.IMREAD_COLOR).mean())  # imread fails on é
        return ReadResult(f"{v}.5", None, self.conf, self.engine_name, [("1", self.conf, [])])


def make_video(path, seconds=4, fps=5):
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 48))
    for s in range(seconds):
        for _ in range(fps):
            w.write(np.full((48, 64, 3), 20 + 40 * s, np.uint8))
    w.release()


def make_cut_video(path, keep=0.6, frames=20, fps=1):
    """An .avi with its end cut off: it opens, says it holds `frames`, and stops early with no error."""
    w = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), fps, (64, 48))
    rng = np.random.default_rng(0)
    for _ in range(frames):
        w.write(rng.integers(0, 255, (48, 64, 3), np.uint8))
    w.release()
    data = path.read_bytes()
    path.write_bytes(data[:int(len(data) * keep)])


class PipelineTests(unittest.TestCase):
    def setUp(self):
        smi = mock.patch.object(pipeline, "_nvidia_smi_query", return_value=None)  # 3-6 s a call
        smi.start()
        self.addCleanup(smi.stop)
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        self.video = self.tmp / "clip.mp4"
        make_video(self.video)
        self.cfg = Config(outputs_dir=str(self.tmp / "out"))
        self.cfg.validation.judge = False
        self.cfg.validation.temporal_check = False
        self.cfg.filter_name = "unfiltered"

    def run_video(self, engine=None, **kw):
        return pipeline.process_video(self.video, self.cfg, engine or Fake(), **kw)

    def test_folders_unique_never_overwritten(self):
        a = self.run_video()
        b = self.run_video()
        c = self.run_video(run_name="my run!")
        self.assertEqual(len({a.parent, b.parent, c.parent}), 3)
        self.assertTrue(all(p.is_file() for p in (a, b, c)))
        self.assertIn("_qwen3.5-9b", a.parent.name)  # local mode: named after the local reader
        self.cfg.backend = "endpoint"
        self.assertIn("qwen-qwen3-vl-4b", self.run_video().parent.name)
        self.assertTrue(c.parent.name.endswith("_my-run"))
        self.assertTrue(a.parent.name.startswith("clip_"))

    def test_time_is_seconds_at_any_rate(self):
        # 4 s at 5 fps. 2.5/s = every 2nd frame; 2/s can't be cut evenly (every 2nd frame is 0.4 s); 9/s
        # is more than the video has, so every frame (0.2 s) is read.
        for rate, want in ((1, [0, 1, 2, 3]), (0.5, [0, 2]), (2.5, [0, 0.4, 0.8, 1.2]), (2, [0, 0.4, 0.8, 1.2]),
                           (9, [0, 0.2, 0.4, 0.6])):
            self.cfg.samples_per_second = rate
            out = self.tmp / f"r{rate}"
            out.mkdir()
            got = [f.second for f in pipeline.sample_frames(self.video, self.cfg, out)]
            self.assertEqual(got[:4], want, rate)
        # 0.7/s on 30 fps is a frame every 43 frames, not every 1/0.7 s; 29.97 fps counts as 30; 0.4 fps works
        for fps, rate, want in ((30, 0.7, [0, 1.433, 2.867]), (29.97, 1, [0, 1, 2]), (0.4, 1, [0, 2.5, 5])):
            w = cv2.VideoWriter(str(self.tmp / "v.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 48))
            for _ in range(100):
                w.write(np.full((48, 64, 3), 90, np.uint8))
            w.release()
            self.cfg.samples_per_second = rate
            out = self.tmp / f"f{fps}"
            out.mkdir()
            self.assertEqual([f.second for f in pipeline.sample_frames(self.tmp / "v.mp4", self.cfg, out)][:3], want, fps)

    def test_picks_the_sharpest_steady_frame_of_each_second(self):
        def shot(text, blur):
            im = np.full((96, 160, 3), 60, np.uint8)
            cv2.putText(im, text, (10, 65), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (255, 255, 255), 3)
            return cv2.GaussianBlur(im, (0, 0), blur)

        old, new = [shot("24.9", 2) for _ in range(8)], [shot("25.1", 1) for _ in range(8)]
        mixed = cv2.addWeighted(shot("24.9", 0.5), 0.6, shot("25.1", 0.5), 0.6, 0)  # the sharpest of all
        self.assertGreater(pipeline._sharpness(mixed), pipeline._sharpness(new[0]))
        flat = [np.full((48, 64, 3), 90, np.uint8) for _ in range(20)]
        with pipeline.ThreadPoolExecutor(4) as ex:
            self.assertIs(pipeline._sharpest(iter([*old, mixed, *new]), ex), new[1])  # not mixed, nor the one after
            self.assertIs(pipeline._sharpest(iter(old), ex), old[0])
            self.assertIs(pipeline._sharpest(iter(flat), ex), flat[0])  # a tie: the first
            self.assertIs(pipeline._sharpest(iter([mixed]), ex), mixed)
            self.assertIsNone(pipeline._sharpest(iter([]), ex))
            # a blinking display in a clean recording: the dark frames are all alike, the lit ones carry some noise
            rng = np.random.default_rng(0)
            lit = [cv2.add(new[0], rng.normal(0, 3, new[0].shape), dtype=cv2.CV_8U) for _ in range(8)]
            self.assertTrue(any(pipeline._sharpest(iter([np.zeros_like(mixed)] * 7 + lit), ex) is f for f in lit))
        want = cv2.Laplacian(cv2.cvtColor(mixed, cv2.COLOR_BGR2GRAY), cv2.CV_64F).var()
        self.assertAlmostEqual(pipeline._sharpness(mixed) / want, 1, places=12)

    def test_cache_hit_skips_engine(self):
        e1, e2 = Fake(), Fake()
        self.run_video(e1)
        self.run_video(e2)
        self.assertEqual(e1.calls, 4)
        self.assertEqual(e2.calls, 0)

    def test_cache_changes_with_engine_settings(self):
        self.run_video(Fake())
        other = Fake()
        other.temperature = 0.7
        self.run_video(other)
        self.assertEqual(other.calls, 4)

    def test_killed_run_resumes(self):
        with self.assertRaises(RuntimeError):
            self.run_video(Fake(die_after=2))
        e = Fake()
        out = self.run_video(e)
        self.assertEqual(e.calls, 2)  # only the missing frames
        self.assertEqual(load_workbook(out).active.max_row, 5)

    def test_torn_cache_line_does_not_eat_next_record(self):
        self.run_video(Fake())
        cache = self.tmp / "out" / pipeline.CACHE_NAME
        cache.write_text(cache.read_text(encoding="utf-8").rstrip("\n")[:-20], encoding="utf-8")
        self.run_video(Fake())  # re-reads the torn frame, appends it after a newline
        e = Fake()
        self.run_video(e)
        self.assertEqual(e.calls, 0)

    def test_cache_changes_with_logprobs(self):
        self.run_video(Fake())
        other = Fake()
        other.logprobs = False
        self.run_video(other)
        self.assertEqual(other.calls, 4)

    def test_cached_read_keeps_confidence_and_char_probs(self):
        self.run_video(Fake(conf=0.42))
        frames = sorted((next((self.tmp / "out").glob("clip_*")) / "all_frames").glob("*.png"))
        got = pipeline.read_frames([pipeline.SampledFrame(0, frames[0])], Fake(),
                                   cache=self.tmp / "out" / pipeline.CACHE_NAME)
        self.assertEqual(got[0].confidence, 0.42)
        self.assertEqual(got[0].char_probs, [["1", 0.42, []]])

    def test_excel_column_fill_chart(self):
        # frames read 20.5, 60.5, 100.5, 140.5; a range check flags the last two
        self.cfg.validation.range_check = True
        self.cfg.validation.range_max = 100
        out = self.run_video()
        ws = load_workbook(out).active
        hdr = [c.value for c in ws[1]]
        self.assertEqual(hdr[:12], pipeline.EXCEL_HEADERS[:12])
        self.assertEqual(hdr[12], "read_confidence")
        self.assertEqual(ws.cell(2, 13).value, 0.99)
        self.assertEqual(ws.cell(2, 10).value, "no")
        self.assertEqual(ws.cell(5, 10).value, "yes")
        self.assertEqual(ws.cell(5, 1).fill.fgColor.rgb[-6:], "FFC7CE")
        self.assertNotEqual(ws.cell(2, 1).fill.fgColor.rgb[-6:], "FFC7CE")
        self.assertEqual(ws.cell(5, 14).value, ws.cell(5, 5).value)
        self.assertIsNone(ws.cell(2, 14).value)
        self.assertEqual(len(ws._charts), 1)
        self.assertEqual(len(ws._charts[0].series), 2)
        self.assertTrue(ws.conditional_formatting)

    def test_none_confidence_is_na(self):
        out = self.run_video(Fake(conf=None))
        self.assertEqual(load_workbook(out).active.cell(2, 13).value, "N/A")

    def test_cancel_during_second_opinion_keeps_every_reading(self):
        self.cfg.validation.judge = True
        cancel = threading.Event()
        judge = Fake()
        judge.engine_name = "fake:judge"

        def progress(stage, cur, total):
            if stage == "judging" and cur == 1:
                cancel.set()

        with self.assertRaises(pipeline.Cancelled) as c:
            self.run_video(judge_engine=judge, progress=progress, cancel=cancel)
        out = pipeline.finalize_partial(c.exception.partial)
        head, *rows = load_workbook(out).active.iter_rows(values_only=True)
        col = lambda name: [r[head.index(name)] for r in rows]
        raw = col("raw_reading")
        self.assertTrue(len(raw) == 4 and all(raw), raw)
        self.assertEqual(col("judge_reading"), [raw[0], None, None, None])
        self.assertEqual(col("judge"), ["agree", None, None, None])
        self.assertEqual(col("confidence"), [1, "N/A", "N/A", "N/A"])
        self.assertIn("4 of 4 frames read, 1 with a second opinion", (out.parent / "settings.txt").read_text())

    def test_reading_starts_before_sampling_ends(self):
        read_one = threading.Event()

        class First(Fake):
            def read(self, image):
                read_one.set()
                return super().read(image)

        real, waited = pipeline._sharpest, []

        def held(window, scorers):  # the second window waits until the first frame has been read
            waited.append(len(waited) == 0 or read_one.wait(10))
            return real(window, scorers)

        log = []
        with mock.patch.object(pipeline, "_sharpest", held):
            out = self.run_video(First(), log=log.append)
        self.assertTrue(all(waited))
        self.assertEqual(load_workbook(out).active.max_row, 5)
        texts = [line[10:].split(":")[0] for line in log]
        self.assertLess(texts.index("Picking frames finished"), texts.index("First read finished"))

    def test_partial_says_how_much_of_the_video_was_read(self):
        make_video(self.video, seconds=5)
        self.cfg.samples_per_second = 5
        cancel, real = threading.Event(), pipeline._sharpest

        def slow(window, scorers):
            time.sleep(0.05)
            return real(window, scorers)

        log = []
        with mock.patch.object(pipeline, "_sharpest", slow), self.assertRaises(pipeline.Cancelled) as c:
            self.run_video(cancel=cancel, log=log.append,
                           progress=lambda s, cur, n: cancel.set() if s == "reading" else None)
        self.assertIn("of about 25 frames read)", log[-1])
        pipeline.finalize_partial(c.exception.partial)
        self.assertIn("of about 25 frames read)", c.exception.partial.settings_path.read_text(encoding="utf-8"))

    def test_cancel_before_the_first_frame(self):
        cancel, log = threading.Event(), []
        cancel.set()
        with self.assertRaises(pipeline.Cancelled):
            self.run_video(cancel=cancel, log=log.append)
        self.assertIn("(0 of an unknown number of frames read)", log[-1])

    def test_cancel_while_still_sampling(self):
        cancel = threading.Event()
        with self.assertRaises(pipeline.Cancelled) as c:
            self.run_video(cancel=cancel, progress=lambda s, cur, n: cancel.set() if (s, cur) == ("sampling", 2) else None)
        partial = c.exception.partial
        self.assertEqual(len(partial.frames), 2)
        self.assertLessEqual(len(partial.results), 2)
        self.assertTrue(pipeline.finalize_partial(partial).is_file())
        e = Fake()
        self.run_video(e)
        self.assertEqual(e.calls, 4 - len(partial.results))  # resumes from the cache

    def test_sampling_and_reading_errors_both_end_the_run(self):
        with mock.patch.object(pipeline, "_sharpest", side_effect=OSError("bad video")), \
                self.assertRaisesRegex(OSError, "bad video"):
            self.run_video()
        with self.assertRaisesRegex(RuntimeError, "killed"):
            self.run_video(Fake(die_after=0))

    def test_two_in_flight_keeps_order_cache_and_cancel(self):
        class Slow(Fake):  # the first read of each pair ends last
            in_flight = 2
            busy = peak = 0
            lock = threading.Lock()

            def read(self, image):
                with self.lock:
                    self.busy += 1
                    self.peak = max(self.peak, self.busy)
                time.sleep(0.05 if int(Path(image).stem[1:]) % 2 else 0.15)
                r = super().read(image)
                with self.lock:
                    self.busy -= 1
                return r

        one = [r[2] for r in load_workbook(self.run_video(Fake())).active.iter_rows(values_only=True)]
        (self.tmp / "out" / pipeline.CACHE_NAME).unlink()
        e = Slow()
        two = [r[2] for r in load_workbook(self.run_video(e)).active.iter_rows(values_only=True)]
        self.assertEqual((two, e.calls, e.peak), (one, 4, 2))
        (self.tmp / "out" / pipeline.CACHE_NAME).unlink()
        cancel = threading.Event()
        with self.assertRaises(pipeline.Cancelled) as c:
            self.run_video(Slow(), cancel=cancel, progress=lambda s, cur, n: cancel.set() if s == "reading" else None)
        self.assertEqual([r.raw_text for r in c.exception.partial.results], one[1:3])  # the one asked for is kept
        self.assertTrue(pipeline.finalize_partial(c.exception.partial).is_file())
        rest = Slow()
        self.run_video(rest)
        self.assertEqual(rest.calls, 2)  # resumes from the cache
        with self.assertRaisesRegex(RuntimeError, "killed"):
            self.cfg.system_prompt = "other"
            dying = Slow(die_after=1)
            dying.system_prompt = "other"
            self.run_video(dying)

    def test_unusual_video_names(self):
        for name in ("clip [1]", "50 \u00b0C \u03b4", "a#b%c"):
            with self.subTest(name=ascii(name)):
                self.video = (self.tmp / f"{name}.mp4").resolve()
                make_video(self.tmp / "plain.mp4")
                (self.tmp / "plain.mp4").replace(self.video)
                e = Fake()
                e.read = lambda p, e=e: ReadResult(str(len(Path(p).read_bytes())), None, 0.9, e.engine_name, [])
                out = self.run_video(e)
                self.assertEqual((out.name, load_workbook(out).active.max_row), (f"{name}.xlsx", 5))

    def test_a_very_long_video_name(self):
        self.video = (self.tmp / f"{'n' * 230}.mp4").resolve()
        make_video(self.tmp / "plain.mp4")
        (self.tmp / "plain.mp4").replace(self.video)
        self.assertEqual(self.run_video(Fake()).name, f"{'n' * 100}.xlsx")

    def test_excel_accepts_the_sheet_name(self):
        for name, want in (("'a'", "a"), ("it's", "it's"), ("''", "video"), ("History", "video"), ("b" * 30 + "'c", "b" * 30)):
            out = pipeline.write_excel(name, [], [], [], self.tmp / "s.xlsx")
            self.assertEqual(load_workbook(out).active.title, want)

    def test_a_sound_only_file_is_refused_not_waited_for(self):
        import wave
        sound = self.tmp / "sound.mp4"
        with wave.open(str(sound), "wb") as w:
            w.setparams((1, 2, 8000, 0, "NONE", ""))
            w.writeframes(bytes(32000))
        with mock.patch.object(cv2, "VideoCapture", wraps=cv2.VideoCapture) as opened, \
                self.assertRaisesRegex(pipeline.VideoError, "Cannot open video"):
            pipeline.sample_frames(sound, self.cfg, self.tmp)
        self.assertEqual(opened.call_args.args[1:], (cv2.CAP_FFMPEG,))  # no other reader gets to try

    def timeline(self, lines):
        """The texts of timeline lines, durations blanked; every line starts with the clock time."""
        for line in lines:
            self.assertRegex(line, r"^\d\d:\d\d:\d\d  \S")
        return [re.sub(r"(\(|total )(\d+ s|\d+:\d\d)", r"\1T", line[10:]) for line in lines]

    def test_timeline_in_window_and_run_log(self):
        self.cfg.validation.judge = True
        judge = Fake()
        judge.engine_name = "fake:judge"
        log = []
        out = self.run_video(judge_engine=judge, log=log.append, place=" (1 of 2)")
        self.assertEqual((out.parent / "run.log").read_text(encoding="utf-8").splitlines(), log)
        self.assertEqual(self.timeline(log), [
            "clip.mp4 (1 of 2) started", "Picking frames and first read started",
            "Picking frames finished: 4 frames (T)", "First read finished: 4 frames (T)", "Second opinion started",
            "Second opinion finished: 4 frames (T)", "Flagged: 1", "Spreadsheet saved, total T"])
        self.assertEqual([pipeline._took(s) for s in (9.6, 129, 3725)], ["10 s", "2:09", "1:02:05"])

    def test_loading_lines_only_for_a_local_model_that_is_not_loaded(self):
        self.cfg.validation.judge = True
        judge = Fake()
        judge.engine_name = "fake:judge"
        engines = {"reader": Fake(), "judge": judge}
        log, loading = [], []

        def scan(server=None):
            log.clear()
            loading.clear()
            with mock.patch.object(pipeline, "make_engine", lambda cfg, role: engines[role]), \
                    mock.patch.object(pipeline, "_SERVER", server):
                pipeline.process_video(self.video, self.cfg, log=log.append,
                                       on_loading=lambda role, model: loading.append((role, model)))
            return self.timeline(log)

        texts = scan()  # no server yet, as with the window tests' fake host
        self.assertEqual(loading, [("reader", "qwen3.5-9b"), ("judge", "glm-4.6v-flash")])
        self.assertEqual(texts[1:3] + texts[6:8], [
            "Loading reader: qwen3.5-9b", "Reader ready (T)",
            "Unloading reader, loading second opinion: glm-4.6v-flash", "Second opinion ready (T)"])
        self.assertNotIn("Second opinion started", texts)

        server = mock.Mock(model=pipeline.model_files(self.cfg.models_dir, "glm-4.6v-flash")[0])
        server.proc.poll.return_value = None  # running, the second opinion still loaded from the last video
        texts = scan(server)
        self.assertIn("Unloading second opinion, loading reader: qwen3.5-9b", texts)
        self.assertEqual(loading, [("reader", "qwen3.5-9b")])  # the judge is "already loaded" here

        server.model = pipeline.model_files(self.cfg.models_dir, "qwen3.5-9b")[0]
        scan(server)
        self.assertEqual([role for role, _ in loading], ["judge"])
        self.cfg.backend = "endpoint"
        scan()
        self.assertEqual(loading, [])

    def test_settings_txt_keeps_its_lines(self):
        """tools/compare_runs.py compares these line by line with v9.5.9: no new lines, same format."""
        self.cfg.validation.judge = True
        judge = Fake()
        judge.engine_name = "fake:judge"
        hms = r"00:00:\d\d\.\d{3}"
        timing = lambda run: (run / "settings.txt").read_text(encoding="utf-8").split("[timing]\n")[1].splitlines()
        lines = timing(self.run_video(judge_engine=judge).parent)
        want = [rf"sampling: {hms}  \(4 frames, read meanwhile\)", f"reading: {hms}", f"judging: {hms}",
                f"validation: {hms}", r"flagged: \d", f"total: {hms}"]
        self.assertEqual(len(lines), len(want), lines)
        for line, pattern in zip(lines, want):
            self.assertRegex(line, f"^{pattern}$")

        cancel = threading.Event()
        cancel.set()
        with self.assertRaises(pipeline.Cancelled) as c:
            self.run_video(cancel=cancel)
        self.assertEqual(timing(c.exception.partial.base),
                         ["CANCELLED during reading (0 of an unknown number of frames read)"])

    def test_a_cut_video_is_warned_about_and_keeps_its_readings(self):
        self.video = self.tmp / "clip.avi"
        make_cut_video(self.video)
        log, warnings = [], []
        out = self.run_video(log=log.append, on_warning=warnings.append)
        read = load_workbook(out).active.max_row - 1
        self.assertLess(read, 19)
        self.assertEqual(warnings, [f"Only {read} of about 20 seconds could be read from clip.avi. The file may be "
                                    "damaged or cut short, or its stated length may be wrong: check that the last "
                                    "reading matches the end of the video. The readings that were made are kept."])
        self.assertIn(f"Warning: {warnings[0]}", (out.parent / "run.log").read_text(encoding="utf-8"))
        texts = self.timeline(log)
        self.assertLess(next(i for i, t in enumerate(texts) if t.startswith("Flagged: ")), texts.index(f"Warning: {warnings[0]}"))

        cancel = threading.Event()  # cancelled: never warned, even with the sampling done
        with self.assertRaises(pipeline.Cancelled):
            self.run_video(cancel=cancel, on_warning=warnings.append,
                           progress=lambda s, cur, n: cancel.set() if s == "validating" or cur == read else None)
        self.assertEqual(len(warnings), 1)

    def test_a_trimmed_mp4_is_measured_by_what_it_plays(self):
        """A trimmed clip can hold frames it does not play, and OpenCV counts them; its header has the real length."""
        cut = self.tmp / "cut.avi"
        make_cut_video(cut)
        self.assertIsNone(pipeline._mp4_seconds(cut))
        warnings, totals = [], set()
        with mock.patch.object(pipeline, "_mp4_seconds", return_value=11):  # plays what was read
            pipeline.sample_frames(cut, self.cfg, self.tmp, on_short=warnings.append, progress=lambda s, cur, n: totals.add(n))
        self.assertEqual((warnings, totals), ([], {11}))  # the progress counts to 11 too, not to 20
        w = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"mp4v"), 5, (64, 48))
        for _ in range(100):
            w.write(np.full((48, 64, 3), 90, np.uint8))
        w.release()
        self.assertAlmostEqual(pipeline._mp4_seconds(self.video), 20, delta=0.3)
        for junk in (b"", b"abc", b"\0" * 64, self.video.read_bytes()[:40]):
            cut.write_bytes(junk)
            self.assertIsNone(pipeline._mp4_seconds(cut))

    def test_healthy_videos_are_never_warned_about(self):
        for fps, rate in ((5, 1), (5, 0.5), (5, 9), (29.97, 1), (30, 0.7), (7.5, 2), (0.4, 1)):
            with self.subTest(fps=fps, rate=rate):
                w = cv2.VideoWriter(str(self.video), cv2.VideoWriter_fourcc(*"mp4v"), fps, (64, 48))
                for _ in range(100):
                    w.write(np.full((48, 64, 3), 90, np.uint8))
                w.release()
                self.cfg.samples_per_second = rate
                out = self.tmp / f"h{fps}_{rate}"
                out.mkdir()
                warnings = []
                pipeline.sample_frames(self.video, self.cfg, out, on_short=warnings.append)
                self.assertEqual(warnings, [])

    def test_a_video_that_cannot_be_read_is_a_video_error(self):
        bad = self.tmp / "bad.mp4"
        bad.write_bytes(b"not a video")
        for self.video, text in ((self.tmp / "gone.mp4", "Video not found"), (bad, "Cannot open video")):
            with self.assertRaisesRegex(pipeline.VideoError, text):
                self.run_video()
        self.video = self.tmp / "clip.mp4"
        with mock.patch.object(pipeline, "_sharpest", return_value=None), \
                self.assertRaisesRegex(pipeline.VideoError, "No frames sampled"):
            self.run_video()

    def test_run_log_has_traceback(self):
        with self.assertRaises(RuntimeError):
            self.run_video(Fake(die_after=1))
        log = (next((self.tmp / "out").glob("clip_*")) / "run.log").read_text(encoding="utf-8")
        self.assertIn("Traceback", log)
        self.assertIn("killed", log)


class CheckGpuTest(unittest.TestCase):
    """What Check GPU answers when the app runs its own models: nothing about LM Studio."""

    def answer(self, utils, make=None, read=None):
        engine = mock.Mock()
        if read:
            engine.read.side_effect = read
        else:
            engine.read.side_effect = lambda img: time.sleep(0.1)  # long enough for the GPU poll
        smi = mock.Mock(side_effect=lambda: utils and [(100, utils, "NVIDIA Test")])
        with mock.patch.object(pipeline, "_nvidia_smi_query", smi), \
                mock.patch.object(pipeline, "make_engine", side_effect=make, return_value=engine):
            return pipeline.check_gpu(Config())

    def test_every_answer(self):
        answers = {"in use": self.answer(80), "NOT on dGPU": self.answer(1), "nvidia-smi unavailable": self.answer(None),
                   "could not be reached: no model": self.answer(80, make=RuntimeError("no model")),
                   "Probe read failed: broke": self.answer(80, read=RuntimeError("broke"))}
        for want, got in answers.items():
            self.assertIn(want, got)
            self.assertNotRegex(got, "(?i)lm ?studio")


if __name__ == "__main__":
    unittest.main()


class FrameSizeTests(unittest.TestCase):
    def test_shrinks_to_long_side_and_never_enlarges(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            w = cv2.VideoWriter(str(d / "big.mp4"), cv2.VideoWriter_fourcc(*"mp4v"), 5, (320, 180))
            for _ in range(10):
                w.write(np.full((180, 320, 3), 90, np.uint8))
            w.release()
            for side, want in ((160, (90, 160)), (0, (180, 320)), (1024, (180, 320))):
                out = d / f"f{side}"
                out.mkdir()
                cfg = Config()
                cfg.frame_long_side = side
                frames = pipeline.sample_frames(d / "big.mp4", cfg, out)
                self.assertEqual(cv2.imread(str(frames[0].frame_path)).shape[:2], want, side)
