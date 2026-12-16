"""ChatEngine against a fake OpenAI-compatible endpoint (stdlib http.server)."""
import json
import math
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
from engine import ChatEngine  # noqa: E402
from validation import normalize  # noqa: E402

PNG = b"\x89PNG fake"


def answer(content, model="m", tokens=None):
    """A chat-completion body; tokens = [(text, p, [(alt, p)...])] adds logprobs."""
    choice = {"message": {"content": content}}
    if tokens:
        choice["logprobs"] = {"content": [
            {"token": t, "logprob": math.log(p),
             "top_logprobs": [{"token": a, "logprob": math.log(q)} for a, q in alts]}
            for t, p, alts in tokens]}
    return 200, {"model": model, "choices": [choice]}


class Fake(BaseHTTPRequestHandler):
    replies, seen = [], []

    def _send(self):
        n = int(self.headers.get("Content-Length") or 0)
        Fake.seen.append((self.path, dict(self.headers), json.loads(self.rfile.read(n)) if n else None))
        status, body = Fake.replies.pop(0)
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    do_GET = do_POST = _send

    def log_message(self, *a):
        pass


class ChatEngineTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = HTTPServer(("127.0.0.1", 0), Fake)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        cls.url = f"http://127.0.0.1:{cls.srv.server_port}/v1"

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        Fake.replies.clear(); Fake.seen.clear()

    def engine(self, **kw):
        return ChatEngine(self.url, "m", "read it", retries=1, **kw)

    def test_confidence_is_min_char_probability(self):
        Fake.replies.append(answer('{"reading": "24.5"}', tokens=[
            ('{"reading": "', 0.99, []), ("24", 0.98, [("24", 0.98), ("21", 0.01)]),
            (".", 0.999, []), ("5", 0.7, [("5", 0.7), ("6", 0.3)]), ('"}', 0.99, [])]))
        r = self.engine().read(PNG)
        self.assertEqual(r.raw_text, '{"reading": "24.5"}')
        self.assertEqual([c for c, _, _ in r.char_probs], list("24.5"))
        self.assertAlmostEqual(r.confidence, 0.7)
        self.assertEqual(r.char_probs[3][2], [("5", 0.7), ("6", 0.3)])
        body = Fake.seen[0][2]
        self.assertEqual((body["seed"], body["temperature"], body["top_logprobs"]), (42, 0.0, 5))
        self.assertEqual(body["response_format"]["type"], "json_schema")
        self.assertNotIn("grammar", body)

    def test_grammar_mode_and_api_key(self):
        Fake.replies.append(answer('{"reading": "7"}'))
        r = self.engine(structured="grammar", api_key="k").read(PNG)
        path, headers, body = Fake.seen[0]
        self.assertTrue(path.endswith("/chat/completions"))
        self.assertIn("grammar", body)
        self.assertEqual((body["cache_prompt"], body["chat_template_kwargs"]), (False, {"enable_thinking": False}))
        self.assertEqual(body["messages"][0]["content"][1], {"type": "text", "text": "read it"})
        self.assertNotIn("response_format", body)
        self.assertEqual(headers.get("Authorization"), "Bearer k")
        self.assertIsNone(r.confidence)  # no logprobs returned -> unmeasured, not invented

    def test_400_drops_top_k_first_and_keeps_confidence(self):
        tok = [('{"reading": "', 0.9, []), ("7", 0.8, []), ('"}', 0.9, [])]
        Fake.replies += [(400, {"error": "top_k"}), answer('{"reading": "7"}', tokens=tok),
                         answer('{"reading": "7"}', tokens=tok)]
        e = self.engine()
        self.assertAlmostEqual(e.read(PNG).confidence, 0.8)
        self.assertAlmostEqual(e.read(PNG).confidence, 0.8)
        self.assertEqual(e.level, 1)
        for _, _, body in Fake.seen[1:]:
            self.assertNotIn("top_k", body)
            self.assertIn("logprobs", body)

    def test_400_steps_down_to_plain_for_the_rest_of_the_run(self):
        Fake.replies += [(400, {}), (400, {}), answer("24.5"), answer("24.6")]
        e = self.engine()
        self.assertEqual(e.read(PNG).raw_text, "24.5")
        self.assertEqual(e.read(PNG).raw_text, "24.6")
        for _, _, body in Fake.seen[2:]:
            for k in ("top_k", "response_format", "grammar", "logprobs"):
                self.assertNotIn(k, body)

    def test_400_no_level_fixes_is_an_error_and_changes_nothing(self):
        Fake.replies += [(400, {"error": "image too large"})] * 3
        e = self.engine()
        with self.assertRaisesRegex(RuntimeError, "HTTP 400"):
            e.read(PNG)
        self.assertEqual(e.level, 0)

    def test_429_retried(self):
        Fake.replies += [(429, {}), answer("24.5")]
        self.assertEqual(self.engine().read(PNG).raw_text, "24.5")

    def test_empty_answer_retried_once(self):
        Fake.replies += [answer(""), answer("24.5")]
        self.assertEqual(self.engine().read(PNG).raw_text, "24.5")
        Fake.replies += [answer(""), answer("")]
        self.assertEqual(self.engine().read(PNG).raw_text, "")  # still a valid (flaggable) result

    def test_5xx_retried(self):
        Fake.replies += [(503, {}), answer("24.5")]
        self.assertEqual(self.engine().read(PNG).raw_text, "24.5")

    def test_model_substitution(self):
        Fake.replies.append(answer("1", model="other"))
        with self.assertRaisesRegex(RuntimeError, "substitution"):
            self.engine().read(PNG)
        Fake.replies.append(answer("1", model="m-2026-01-01"))  # dated name of the same model
        self.engine().read(PNG)

    def test_plain_answer_confidence_covers_only_the_number(self):
        Fake.replies.append(answer("It is 24.5", tokens=[("It", 0.1, []), (" is", 0.2, []), (" ", 0.9, []),
                                                         ("24", 0.95, []), (".5", 0.9, [])]))
        r = self.engine().read(PNG)
        self.assertEqual("".join(c for c, _, _ in r.char_probs), "24.5")
        self.assertAlmostEqual(r.confidence, 0.9)

    def test_misaligned_or_null_logprobs_give_no_confidence(self):
        Fake.replies.append(answer("24.5", tokens=[("<th", 0.5, []), ("ink>", 0.5, [])]))  # hidden tokens
        self.assertIsNone(self.engine().read(PNG).confidence)
        Fake.replies.append((200, {"model": "m", "choices": [{"message": {"content": "24.5"}, "logprobs": {
            "content": [{"token": "24.5", "logprob": None}]}}]}))
        self.assertIsNone(self.engine().read(PNG).confidence)

    def test_hosted_endpoint_is_lenient(self):
        e = self.engine()
        e.local = False
        Fake.replies += [(404, {}), answer("1", model="vendor/other-name")]
        e.verify_model_available()  # warns, does not block
        self.assertEqual(e.read(PNG).raw_text, "1")

    def test_verify_model_available(self):
        Fake.replies += [(200, {"data": [{"id": "m"}]}), (200, {"data": [{"id": "x"}]})]
        self.engine().verify_model_available()
        with self.assertRaisesRegex(RuntimeError, "not available"):
            self.engine().verify_model_available()

    def test_unreachable(self):
        with self.assertRaisesRegex(RuntimeError, "Cannot reach"):
            ChatEngine("http://127.0.0.1:9/v1", "m", "p", retries=0, timeout=2).read(PNG)

    def test_json_answer_normalizes_downstream(self):
        self.assertEqual(normalize('{"reading": "24.5"}'), ("24.5", False))
        self.assertEqual(normalize('{"reading": "-3.5"}', "N.N", True), ("-3.5", False))


if __name__ == "__main__":
    unittest.main()
