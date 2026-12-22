"""bench - run local models over the saved frames of the validated videos.

  python tools/bench.py [model ...] [--limit N]    read frames (resumes where it stopped)
  python tools/bench.py --report                   accuracy, cutoffs, digit confusion map,
                                                   plus <model>.xlsx (one sheet per video, every frame;
                                                   full top-5 per char stays in the .jsonl)

Each validated sheet row N s was read from the saved debug frame tNNNN_original.png, so every
model sees exactly the image behind the hand-checked value. Results go to lab-data-archive/bench/
(git-ignored: they are measured readings). Greedy decoding, fixed seed, one server slot.

--clean (with either form): frames are sampled from the video the way the app does it
(sharpest frame per second, unfiltered) instead of the debug frames, which carry V6's reading
in a banner. Results go to lab-data-archive/bench-clean/.
--size N (with either form): shrink each frame to an N-pixel long side before it is sent (never
enlarged); results go to <out>-sN/. Prompt tokens are recorded per frame.
--masked: the same debug frames with the banner painted black (lab-data-archive/bench-masked/), to test
whether the models were reading V6's text.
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
CLEAN = "--clean" in sys.argv
MASKED = "--masked" in sys.argv
SIZE = int(sys.argv[sys.argv.index("--size") + 1]) if "--size" in sys.argv else None
BASE = ROOT / "lab-data-archive" / ("bench-clean" if CLEAN else "bench-masked" if MASKED else "bench")
OUT = BASE.with_name(f"{BASE.name}-s{SIZE}") if SIZE else BASE  # frames stay in BASE
BANNER_ROWS = 70  # V6 debug frames: reading/conf banner and "Candidates" line live in the top rows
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


def clean_frames(video: Path) -> dict[int, Path]:
    """{second: frame} sampled from the video by the app's own sampler (laplacian, unfiltered)."""
    from pipeline import sample_frames
    from config import Config
    d = BASE / "frames" / video.name
    if not d.exists():
        tmp = d.with_name(d.name + ".partial")
        tmp.mkdir(parents=True, exist_ok=True)
        print(f"  sampling {video.name}", flush=True)
        sample_frames(next(video.glob("*.mp4")), Config(filter_name="unfiltered", frame_long_side=0), tmp)
        tmp.rename(d)
    sheet = load_sheet(validated_sheet(video))
    return {t: d / f"t{t:04d}.png" for t in sheet
            if sheet[t]["actual"] is not None and (d / f"t{t:04d}.png").exists()}


def masked_frames(video: Path) -> dict[int, Path]:
    """The debug frames with V6's banner painted black, so the model sees only the display."""
    import cv2
    d = BASE / "frames" / video.name
    d.mkdir(parents=True, exist_ok=True)
    out = {}
    for t, src in frames_for(video).items():
        dst = d / f"t{t:04d}.png"
        if not dst.exists():
            im = cv2.imread(str(src))
            im[:BANNER_ROWS] = 0
            cv2.imwrite(str(dst), im)
        out[t] = dst
    return out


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
    data = img.read_bytes()
    if SIZE:
        import cv2, numpy as np
        a = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        k = SIZE / max(a.shape[:2])
        if k < 1:
            a = cv2.resize(a, (round(a.shape[1] * k), round(a.shape[0] * k)), interpolation=cv2.INTER_AREA)
        data = cv2.imencode(".png", a)[1].tobytes()
    b64 = base64.b64encode(data).decode()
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
            "mean": statistics.fmean(ps), "sd": statistics.pstdev(ps), "tokens": r["usage"]["prompt_tokens"]}


def run(names: list[str], limit: int | None) -> None:
    videos = [d for d in sorted(VALIDATED.iterdir()) if d.is_dir() and not d.name.startswith("_")]
    pick = clean_frames if CLEAN else masked_frames if MASKED else frames_for
    work = {v.name: sorted(pick(v).items())[:limit] for v in videos}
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


NINES_CAP = 6  # p = 1.0 exactly (log-prob 0) is drawn as 0.999999


def nines(p: float) -> float:
    """-log10(1 - p): 0.9 -> 1, 0.99 -> 2, 0.999 -> 3. Spreads out confidences close to 1."""
    return min(-math.log10(max(1 - p, 1e-12)), NINES_CAP)


def plot_confusion(name: str, confusion: dict, zmin: float) -> None:
    """3D scatter, one point per digit read: actual digit (x), digit read (y), confidence (z, log
    scale in "nines"), jittered within each cell.
    Green = right, red = misread. Every model's plot shares the z floor zmin so they compare."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import random
    rng = random.Random(0)  # fixed jitter: same plot every run
    ax = plt.figure(figsize=(9, 7)).add_subplot(projection="3d")
    for (read, actual), ps in confusion.items():
        if not (read.isdigit() and actual.isdigit()):
            continue
        x, y, ok = int(actual), int(read), read == actual
        ax.scatter([x + rng.uniform(-0.3, 0.3) for _ in ps], [y + rng.uniform(-0.3, 0.3) for _ in ps],
                   [nines(q) for q in ps], s=6 if ok else 30, alpha=0.25 if ok else 1.0,
                   color="tab:green" if ok else "tab:red", depthshade=False)
    ticks = [k for k in range(NINES_CAP + 1) if k >= zmin]
    ticks = [zmin] + ticks if zmin < ticks[0] - 0.3 else ticks
    ax.set_zticks(ticks)
    ax.set_zticklabels([f"{1 - 10 ** -k:.{max(math.ceil(k), 2)}f}" for k in ticks])
    ax.set(xlabel="actual digit", ylabel="digit read", zlabel="confidence (log scale)",
           zlim=(zmin, NINES_CAP + 0.3), xticks=range(10), yticks=range(10),
           title=f"{name}: every digit read (red = misread)")
    plt.savefig(OUT / f"{name}.confusion3d.png", dpi=120, bbox_inches="tight")
    plt.close()


def report() -> None:
    lines = ["# Bench report", ""]
    confusions = {}
    for name in sorted(p.name for p in OUT.iterdir() if p.is_dir() and p.name in MODELS):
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
        confusions[name] = confusion
    lows = [q for c in confusions.values() for (r, a), ps in c.items() if r.isdigit() and a.isdigit()
            for q in ps]
    if lows:
        zmin = max(nines(min(lows)) - 0.1, 0)  # a little below the lowest bar of any model
        for name, confusion in confusions.items():
            plot_confusion(name, confusion, zmin)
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
