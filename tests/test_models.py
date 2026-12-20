"""Model manager: status, download (faked), delete that spares other files."""
import sys
import tempfile
import types
import unittest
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
