"""engine - one OCR engine for any OpenAI-compatible chat endpoint.

Reads one image, returns a ReadResult. Covers the bundled llama-server, LM Studio
and hosted APIs (key optional). Confidence is measured from token
log-probabilities, never self-reported; endpoints without them give None.
"""
from __future__ import annotations

import base64
import json
import logging
import math
import re
import mimetypes
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, Protocol, runtime_checkable

import requests

# Number-only answer. GBNF for llama.cpp (no stray whitespace tokens to blur the
# probabilities); the same shape as a JSON schema for other endpoints.
GRAMMAR = r'root ::= "{\"reading\": \"" "-"? [0-9]+ ("." [0-9]+)? "\"}"'
SCHEMA = {"type": "object", "properties": {"reading": {"type": "string", "pattern": r"^-?\d+(\.\d+)?$"}},
          "required": ["reading"], "additionalProperties": False}

Structured = Literal["grammar", "json_schema", "none"]


@dataclass
class ReadResult:
    """Normalized result of reading one image. Engine-agnostic."""
    raw_text: str             # exactly what the model output
    value: str | None         # parsed/normalized reading (filled downstream)
    confidence: float | None  # min per-character probability of the reading; None if unmeasured
    engine_name: str
    # one (char, p, [(alt, p), ...top 5]) per character of the reading, when measured
    char_probs: list | None = field(default=None, repr=False)


@runtime_checkable
class Engine(Protocol):
    """Every engine reads one image and returns a ReadResult."""
    engine_name: str

    def read(self, image: str | Path | bytes) -> ReadResult: ...


def _encode_image(image: str | Path | bytes) -> str:
    """Return a data: URL for the image, from a file path or raw bytes."""
    if isinstance(image, (str, Path)):
        path = Path(image)
        if not path.is_file():
            raise FileNotFoundError(f"Image not found: {path}")
        mime = mimetypes.guess_type(path.name)[0] or "image/png"
        data = path.read_bytes()
    elif isinstance(image, bytes):
        mime = "image/png"
        data = image
    else:
        raise TypeError(f"Unsupported image type: {type(image)!r}")
    b64 = base64.b64encode(data).decode("ascii")
    return f"data:{mime};base64,{b64}"


NUMBER = re.compile(r"(?:-\s*)?\d+\.?\d*")  # same token as validation.NUMBER (import would be circular)


def _reading_span(content: str) -> tuple[str, int] | None:
    """The reading inside the answer and where it starts: the JSON field, else the
    first number, so confidence covers the same characters normalize() keeps."""
    try:
        reading = json.loads(content)["reading"]
        return reading, content.index(reading, content.index('"reading"') + 9)
    except (ValueError, KeyError, TypeError, AttributeError):
        m = NUMBER.search(content.replace(",", "."))
        return (content[m.start():m.end()], m.start()) if m else None


def char_probs(content: str, logprobs: list[dict]) -> list | None:
    """Map token log-probabilities onto the characters of the reading."""
    span = _reading_span(content)
    if span is None:
        return None
    reading, start = span
    out, pos = [], 0
    try:
        for tok in logprobs:
            p = math.exp(tok["logprob"])
            alts = [(a["token"], round(math.exp(a["logprob"]), 5)) for a in tok.get("top_logprobs") or []]
            for ch in tok["token"]:
                if start <= pos < start + len(reading):
                    out.append((ch, round(p, 6), alts))
                pos += 1
    except (KeyError, TypeError):  # a provider sent null/missing logprobs: unmeasured, not a crash
        return None
    # tokens that do not spell the answer (e.g. hidden think tokens) cannot be trusted
    return out if "".join(c for c, _, _ in out) == content[start:start + len(reading)] else None


class ChatEngine:
    """OCR engine for any OpenAI-compatible /chat/completions endpoint.

    Stateless per call: a fresh [system, image] message list each read. Greedy
    decoding with a fixed seed. If the endpoint rejects optional fields with a 400,
    it steps down (drop top_k, then structured output and log-probabilities) and
    keeps the first level that works for the rest of the run, logging the change;
    a request no level fixes is an error and changes nothing.
    """

    def __init__(
        self,
        base_url: str,
        model_id: str,
        system_prompt: str,
        temperature: float = 0.0,
        top_k: int = 1,
        max_tokens: int = 32,
        timeout: float = 120.0,
        api_key: str | None = None,
        seed: int = 42,
        structured: Structured = "json_schema",
        logprobs: bool = True,
        retries: int = 2,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model_id = model_id
        self.system_prompt = system_prompt
        self.temperature = temperature
        self.top_k = top_k
        self.max_tokens = max_tokens
        self.timeout = timeout
        self.seed = seed
        self.structured = structured
        self.logprobs = logprobs
        self.retries = retries
        self.level = 0  # 0 full, 1 without top_k, 2 plain (no structured output, no logprobs)
        self.local = re.match(r"https?://(localhost|127\.0\.0\.1|\[::1\])[:/]", self.base_url + "/") is not None
        self.headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.engine_name = f"chat:{model_id}"

    def _request(self, method: str, path: str, **kw) -> requests.Response:
        """HTTP with retry on transport errors and 5xx; 4xx returned to the caller."""
        url = f"{self.base_url}{path}"
        for attempt in range(self.retries + 1):
            try:
                resp = requests.request(method, url, headers=self.headers, timeout=self.timeout, **kw)
            except requests.exceptions.RequestException as e:
                if attempt == self.retries:
                    raise RuntimeError(f"Cannot reach the endpoint at {url}. Is the server running? "
                                       f"Original error: {e}") from e
            else:
                retryable = resp.status_code >= 500 or resp.status_code in (408, 429)
                if not retryable or attempt == self.retries:
                    return resp
                wait = resp.headers.get("Retry-After", "")
                time.sleep(min(float(wait), 60) if wait.isdigit() else 2 ** attempt)
                continue
            time.sleep(2 ** attempt)
        raise AssertionError("unreachable")

    def list_models(self) -> list[str]:
        resp = self._request("GET", "/models")
        if resp.status_code != 200:
            raise RuntimeError(f"/models returned HTTP {resp.status_code}: {resp.text[:200]}")
        return [d.get("id") for d in resp.json().get("data", [])]

    def verify_model_available(self) -> None:
        """Fail fast if the model id is not offered: LM Studio silently substitutes
        the loaded model for an unknown id, which would make a judge share the
        reader's failure modes. Hosted APIs may have no /models or not list every
        usable id, so there it only warns."""
        try:
            ids = self.list_models()
            if self.model_id not in ids:
                raise RuntimeError(f"Model '{self.model_id}' is not available at {self.base_url}. "
                                   f"Available: {ids}. Check the model id and that it is downloaded.")
        except RuntimeError as e:
            if self.local:
                raise
            logging.warning("%s (continuing: hosted endpoint)", e)

    def _payload(self, data_url: str, level: int) -> dict:
        payload = {
            "model": self.model_id,
            # same layout the bench calibrated: image, then the instruction, one user turn
            "messages": [{"role": "user", "content": [
                {"type": "image_url", "image_url": {"url": data_url}},
                {"type": "text", "text": self.system_prompt}]}],
            "temperature": self.temperature,
            "seed": self.seed,
            "max_tokens": self.max_tokens,
            "stream": False,
        }
        if level == 0:
            payload["top_k"] = self.top_k  # not in the OpenAI spec; greedy anyway at temperature 0
        if level == 2:
            return payload
        if self.structured == "grammar":  # llama.cpp only: also no prompt cache, no thinking
            payload.update(grammar=GRAMMAR, cache_prompt=False,
                           chat_template_kwargs={"enable_thinking": False})
        elif self.structured == "json_schema":
            payload["response_format"] = {"type": "json_schema",
                                          "json_schema": {"name": "reading", "strict": True, "schema": SCHEMA}}
        if self.logprobs:
            payload["logprobs"] = True
            payload["top_logprobs"] = 5
        return payload

    def _complete(self, data_url: str) -> dict:
        resp = self._request("POST", "/chat/completions", json=self._payload(data_url, self.level))
        for level in range(self.level + 1, 3):
            if resp.status_code != 400:
                break
            retry = self._request("POST", "/chat/completions", json=self._payload(data_url, level))
            if retry.status_code == 200:
                logging.warning("%s rejected optional fields (%s); reading at level %d from now on%s",
                                self.base_url, resp.text[:120], level,
                                " - no confidence" if level == 2 else "")
                self.level, resp = level, retry
        if resp.status_code != 200:
            raise RuntimeError(f"Endpoint returned HTTP {resp.status_code} for model "
                               f"'{self.model_id}': {resp.text[:300]}")
        try:
            data = resp.json()
            data["choices"][0]["message"]
        except (ValueError, KeyError, IndexError, TypeError) as e:
            raise RuntimeError(f"Unexpected response shape: {resp.text[:300]}") from e
        # Backstop against silent model substitution (LM Studio serves whatever is loaded).
        # Local servers only: hosted routers rename models legitimately. A dated suffix
        # (m -> m-2026-01-01) is the same model.
        served = data.get("model")
        if (self.local and isinstance(served, str) and served
                and not re.fullmatch(re.escape(self.model_id) + r"(-\d[\d-]*)?", served, re.I)):
            raise RuntimeError(f"Endpoint served '{data['model']}' but '{self.model_id}' was requested "
                               f"(silent model substitution).")
        return data

    def read(self, image: str | Path | bytes) -> ReadResult:
        data_url = _encode_image(image)
        data = self._complete(data_url)
        if not (data["choices"][0]["message"].get("content") or "").strip():
            data = self._complete(data_url)  # one retry on an empty answer
        choice = data["choices"][0]
        content = choice["message"].get("content") or ""
        probs = None
        if (choice.get("logprobs") or {}).get("content"):
            probs = char_probs(content, choice["logprobs"]["content"])
        # A 200 with empty/garbage text is a VALID result (stored raw, flagged
        # downstream by the format check), not a crash.
        return ReadResult(
            raw_text=content.strip(),
            value=None,
            confidence=min(p for _, p, _ in probs) if probs else None,
            engine_name=self.engine_name,
            char_probs=probs,
        )
