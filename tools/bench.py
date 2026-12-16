"""bench - run local models over the saved frames of the validated videos.

  python tools/bench.py [model ...] [--limit N]    read frames (resumes where it stopped)
  python tools/bench.py --report                   accuracy, cutoffs, digit confusion map,
                                                   plus <model>.xlsx (one sheet per video, every frame;
                                                   full top-5 per char stays in the .jsonl)

Each validated sheet row N s was read from the saved debug frame tNNNN_original.png, so every
model sees exactly the image behind the hand-checked value. Results go to lab-data/bench/
(git-ignored: they are measured readings). Greedy decoding, fixed seed, one server slot.
"""
from __future__ import annotations

import base64
import json
import math
import re
import socket
import statistics
import subprocess
import sys
import time
import urllib.request
from collections import defaultdict
from pathlib import Path

from openpyxl import Workbook

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "modules"))
from config import LOCAL_MODELS  # noqa: E402
from scorer import VALIDATED, load_sheet, score, validated_sheet

ROOT = Path(__file__).resolve().parent.parent
SERVER = ROOT / "runtime" / "llama" / "b13360" / "cuda" / "llama-server.exe"
OUT = ROOT / "lab-data" / "bench"
MODELS = LOCAL_MODELS  # name: (folder, weights, mmproj), shared with the app
PROMPT = 'Read the number on the digital display. Answer as JSON: {"reading": "<number>"}.'
GRAMMAR = 'root ::= "{\\"reading\\": \\"" "-"? [0-9]+ ("." [0-9]+)? "\\"}"'


def frames_for(video: Path) -> dict[int, Path]:
    """{second: frame} from the debug folder whose saved readings agree most with the sheet."""
    sheet = load_sheet(validated_sheet(video))
    best, best_hits = {}, -1
    for folder in video.glob("past-runs/**/all_readings"):
        frames, hits = {}, 0
        for info in folder.glob("t*_info.txt"):
            t = int(info.name[1:5])
            img = folder / f"t{t:04d}_original.png"
            if t in sheet and img.exists():
                frames[t] = img
                m = re.search(r"Temperature: ([-\d.]+)", info.read_text(errors="ignore"))
                hits += bool(m and sheet[t]["read"] is not None
                             and abs(float(m.group(1)) - sheet[t]["read"]) < 1e-6)
        if hits > best_hits:
            best, best_hits = frames, hits
    return {t: p for t, p in best.items() if sheet[t]["actual"] is not None}


def _post(port: int, path: str, body: dict | None = None):
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data,
                                 {"Content-Type": "application/json"})
    return json.load(urllib.request.urlopen(req, timeout=120))


def start_server(name: str) -> tuple[subprocess.Popen, int]:
    folder, weights, mmproj = MODELS[name]
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    d = ROOT / "models" / folder
    OUT.mkdir(parents=True, exist_ok=True)
    log = open(OUT / f"{name}.server.log", "w")
    proc = subprocess.Popen([str(SERVER), "-m", str(d / weights), "--mmproj", str(d / mmproj),
                             "-ngl", "99", "-c", "4096", "-np", "1", "--port", str(port), "--jinja"],
                            stdout=log, stderr=subprocess.STDOUT)
    for _ in range(300):
        if proc.poll() is not None:
            raise RuntimeError(f"llama-server exited, see {log.name}")
        try:
            if _post(port, "/health")["status"] == "ok":
                return proc, port
        except Exception:
            time.sleep(1)
    proc.kill()
    raise RuntimeError("llama-server did not become ready in 300 s")


def read_frame(port: int, img: Path) -> dict:
    b64 = base64.b64encode(img.read_bytes()).decode()
    r = _post(port, "/v1/chat/completions", {
        "messages": [{"role": "user", "content": [
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}},
            {"type": "text", "text": PROMPT}]}],
        "temperature": 0, "top_k": 1, "seed": 42, "max_tokens": 24, "grammar": GRAMMAR,
        "logprobs": True, "top_logprobs": 5, "cache_prompt": False,
        "chat_template_kwargs": {"enable_thinking": False}})
    content = r["choices"][0]["message"]["content"]
    reading = json.loads(content)["reading"]
    start = content.index(reading, content.index("reading") + 8)
    chars, pos = [], 0  # one entry per character of the reading: (char, p, top alternatives)
    for tok in r["choices"][0]["logprobs"]["content"]:
        p = math.exp(tok["logprob"])
        alts = [(a["token"], round(math.exp(a["logprob"]), 5)) for a in tok["top_logprobs"]]
        for ch in tok["token"]:
            if start <= pos < start + len(reading):
                chars.append((ch, round(p, 6), alts))
            pos += 1
    ps = [c[1] for c in chars]
    return {"reading": reading, "chars": chars, "min": min(ps), "max": max(ps),
            "mean": statistics.fmean(ps), "sd": statistics.pstdev(ps)}


def run(names: list[str], limit: int | None) -> None:
    videos = [d for d in sorted(VALIDATED.iterdir()) if d.is_dir() and not d.name.startswith("_")]
    work = {v.name: sorted(frames_for(v).items())[:limit] for v in videos}
    total = sum(map(len, work.values()))
    for name in names:
        print(f"\n== {name}: {total} frames over {len(work)} videos", flush=True)
        proc, port = start_server(name)
        try:
            done, right, t0, new = 0, 0, time.time(), 0
            for video, frames in work.items():
                truth = load_sheet(validated_sheet(VALIDATED / video))
                path = OUT / name / f"{video}.jsonl"
                path.parent.mkdir(parents=True, exist_ok=True)
                have = {json.loads(l)["t"]: json.loads(l) for l in path.open()} if path.exists() else {}
                with path.open("a") as f:
                    for t, img in frames:
                        rec = have.get(t)
                        if rec is None:
                            try:
                                rec = {"t": t, **read_frame(port, img)}
                            except Exception as e:  # keep going; the error is recorded
                                rec = {"t": t, "reading": None, "error": str(e)[:200]}
                            f.write(json.dumps(rec) + "\n")
                            f.flush()
                            new += 1
                        done += 1
                        right += rec["reading"] is not None and abs(
                            float(rec["reading"]) - truth[t]["actual"]) < 1e-6
                        rate = (time.time() - t0) / new if new else 0
                        bar = "#" * int(30 * done / total)
                        print(f"\r  [{bar:30}] {done}/{total}  acc {100*right/done:5.1f}%  "
                              f"{rate:4.2f}s/frame  eta {rate*(total-done)/60:4.1f} min  {video[:20]:20}",
                              end="", flush=True)
            print(flush=True)
        finally:
            proc.terminate()
            proc.wait(10)


def _calibrate(rows: list[tuple[float, bool]]) -> dict:
    """Highest cutoff c with conf <= c flagging >= 95% of wrong reads; how many right ones it flags."""
    wrong = sorted(c for c, ok in rows if not ok)
    if not wrong:
        return {"cutoff": None, "note": "no wrong reads"}
    c = wrong[math.ceil(0.95 * len(wrong)) - 1]
    right = [x for x, ok in rows if ok]
    # rank separation: chance a random wrong read scores below a random right one (AUC)
    auc = (sum((w < r) + 0.5 * (w == r) for w in wrong for r in right) / (len(wrong) * len(right))
           if right else float("nan"))
    return {"cutoff": c, "right_flagged": sum(x <= c for x in right), "right": len(right),
            "wrong": len(wrong), "auc": auc}


def report() -> None:
    lines = ["# Bench report", ""]
    for name in sorted(p.name for p in OUT.iterdir() if p.is_dir()):
        rows, per_video, confusion = [], [], defaultdict(list)
        wb = Workbook(); wb.remove(wb.active)
        for path in sorted((OUT / name).glob("*.jsonl")):
            truth = load_sheet(validated_sheet(VALIDATED / path.stem))
            recs = [json.loads(l) for l in path.open()]
            run_ = {r["t"]: {"read": float(r["reading"]) if r["reading"] else None,
                             "flagged": False} for r in recs}
            per_video.append((path.stem, score(run_, truth)))
            ws = wb.create_sheet(path.stem[:31])
            width = max((len(r.get("chars", [])) for r in recs), default=0)
            ws.append(["time_s", "actual", "reading", "correct", "min_p", "mean_p", "max_p", "sd_p"]
                      + [h for i in range(1, width + 1)
                         for h in (f"char{i}", f"p{i}", f"char{i}_2nd", f"p{i}_2nd")])
            for r in recs:
                actual = truth[r["t"]]["actual"]
                ok = r["reading"] is not None and abs(float(r["reading"]) - actual) < 1e-6
                rows.append((r.get("min", 0.0), ok))
                ws.append([r["t"], actual, r["reading"], int(ok), r.get("min"), r.get("mean"), r.get("max"),
                           r.get("sd")]
                          + [v for c, p, alts in r.get("chars", [])
                             for v in (c, p, *(alts[1] if len(alts) > 1 else (None, None)))])
                if r["reading"]:
                    dec = len(r["reading"].partition(".")[2])
                    want = f"{actual:.{dec}f}"
                    if len(want) == len(r["reading"]):
                        for (ch, p, _), w in zip(r["chars"], want):
                            confusion[(ch, w)].append(p)
        n = sum(s["rows"] for _, s in per_video)
        acc = sum(s["right"] for _, s in per_video) / n
        cal = _calibrate(rows)
        lines += [f"## {name}", f"Overall accuracy {100*acc:.1f}% over {n} frames.", "",
                  "| video | rows | acc% | wrong |", "|---|---|---|---|"]
        lines += [f"| {v} | {s['rows']} | {100*s['accuracy']:.1f} | {s['wrong']} |" for v, s in per_video]
        lines += ["", f"Calibration (min token probability): {json.dumps(cal)}", "",
                  "Digit confusion (read -> actual: count, median p), mismatches only:", ""]
        for (ch, w), ps in sorted(confusion.items(), key=lambda kv: -len(kv[1])):
            if ch != w:
                lines.append(f"- {ch} -> {w}: {len(ps)}, median p {statistics.median(ps):.3f}")
        lines.append("")
        wb.save(OUT / f"{name}.xlsx")
    (OUT / "report.md").write_text("\n".join(lines), encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    args = sys.argv[1:]
    if "--report" in args:
        report()
    else:
        limit = int(args[args.index("--limit") + 1]) if "--limit" in args else None
        names = [a for a in args if a in MODELS] or list(MODELS)
        run(names, limit)
