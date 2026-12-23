"""make_videos - draw test videos of a digital display whose true reading is known at every moment.

  python tools/make_videos.py OUT [--set work|aside] [--only NAME ...] [--seconds 32]

Each clip changes one thing (CONDITIONS) on one of two displays: "lcd", dark seven-segment digits, or "screen", a
font on a lit colour screen. The first half is mild, the second half strong. Writes NAME.mp4 and NAME.csv
(time_s,reading: one row per change), which tools/scorer.py takes as the truth. Same set and name, same video.
The two sets use other seeds, fonts and colours: tune on "work", and look at "aside" only to confirm.
Needs ffmpeg on the PATH and the fonts that come with Windows.
"""
from __future__ import annotations

import argparse
import csv
import math
import random
import subprocess
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

FPS, W, H = 15, 1280, 720
CONDITIONS = ("plain", "glare", "blur", "tilt", "lowlight", "lowcontrast", "small", "minus", "point", "changing",
              "othernumbers", "compressed")
STYLES = ("lcd", "screen")
NAMES = [f"{c}-{s}" for c in CONDITIONS for s in STYLES] + ["plain-led"]  # led: lit red or green segments on black
FONTS = {"work": ("arialbd.ttf", "segoeuib.ttf", "calibrib.ttf"), "aside": ("verdanab.ttf", "bahnschrift.ttf", "tahomabd.ttf")}
SEGMENTS = {"0": "abcdef", "1": "bc", "2": "abged", "3": "abgcd", "4": "fgbc", "5": "afgcd", "6": "afgedc", "7": "abc",
            "8": "abcdefg", "9": "abcdfg", "-": "g"}


def readings(rng: random.Random, seconds: float, condition: str) -> list[tuple[float, str]]:
    """(from when, reading): a slow drift in steps of 0.1 to 0.4, like a thermometer."""
    value, t, out = rng.randrange(150, 900), 0.0, []
    trend = rng.choice((-1, 1))
    while t < seconds:
        out.append((round(t, 3), f"{'-' if condition == 'minus' else ''}{value / 10:.1f}"))
        t += rng.uniform(0.35, 0.8) if condition == "changing" else rng.uniform(0.6, 2.6)
        if rng.random() < 0.15:
            trend = -trend
        value += trend * rng.randint(1, 4)
        value = min(max(value, 105), 990)
    return out


def _segments(d: ImageDraw.ImageDraw, x: float, y: float, w: float, h: float, on: str, color) -> None:
    """One seven-segment digit; each segment a six-sided bar."""
    k, m, gap = w * 0.19, h / 2, w * 0.025
    places = {"a": (0, 0, 1, 0), "g": (0, m, 1, m), "d": (0, h, 1, h), "f": (0, 0, 0, m), "b": (1, 0, 1, m),
              "e": (0, m, 0, h), "c": (1, m, 1, h)}
    for s in on:
        x0, y0, x1, y1 = places[s]
        ax, ay, bx, by = x + x0 * w, y + y0, x + x1 * w, y + y1
        c = k / 2
        if y0 == y1:
            ax, bx = ax + gap, bx - gap
            pts = [(ax, ay), (ax + c, ay - c), (bx - c, by - c), (bx, by), (bx - c, by + c), (ax + c, ay + c)]
        else:
            ay, by = ay + gap, by - gap
            pts = [(ax, ay), (ax + c, ay + c), (bx + c, by - c), (bx, by), (bx - c, by - c), (ax - c, ay + c)]
        d.polygon([(px - 0.09 * (py - y), py) for px, py in pts], fill=color)  # slanted like the real ones


class Look:
    """Everything that stays the same during one clip."""

    def __init__(self, name: str, which: str) -> None:
        self.condition, self.style = name.rsplit("-", 1)
        rng = self.rng = random.Random(zlib.crc32(f"{which}/{name}".encode()))
        self.np = np.random.default_rng(rng.randrange(2**32))
        self.font = f"C:/Windows/Fonts/{rng.choice(FONTS[which])}"
        shade = rng.randint(38, 80) if rng.random() < 0.6 else rng.randint(150, 205)
        self.body = tuple(shade + rng.randint(-8, 8) for _ in range(3))
        if self.style == "lcd":
            g = rng.randint(150, 185)
            self.panel, self.ink = (g - 12, g, g - rng.randint(18, 40)), (28, 32, 30)
        elif self.style == "led":
            self.panel, self.ink = (14, 10, 10), rng.choice([(255, 60, 40), (70, 255, 110)])
        else:
            self.panel = rng.choice([(30, 60, 120), (20, 90, 80), (110, 40, 45), (25, 25, 30), (70, 50, 110)])
            self.ink = (240, 244, 246)
        # the table behind it: slow colour changes plus grain
        rough = self.np.normal(0, 1, (12, 20, 1)).repeat(3, 2) * rng.uniform(5, 14)
        grey = rng.randint(70, 175)
        base = np.array([grey + rng.randint(0, 22), grey, grey - rng.randint(0, 30)], float)  # wood, steel, paper
        self.table = cv2.resize(rough, (W, H), interpolation=cv2.INTER_CUBIC) + base
        self.table += cv2.GaussianBlur(self.np.normal(0, 14, (H, W, 1)), (0, 0), 1.2)[..., None]
        self.table = self.table.astype(np.float32)
        # sensor noise: one big field, read from another random place in every frame
        self.noise = cv2.resize(self.np.normal(0, 1, (H, W, 3)).astype(np.float32), (2 * W, 2 * H))
        light = np.linspace(rng.uniform(0.75, 0.95), rng.uniform(1.0, 1.15), W)[None, :, None]
        self.light = (light * np.linspace(rng.uniform(0.9, 1.05), rng.uniform(0.8, 1.0), H)[:, None, None]).astype(np.float32)
        self.angle, self.phase = rng.uniform(-1.5, 1.5), [rng.uniform(0, 6.28) for _ in range(6)]
        self.clock = f"{rng.randint(1, 12)}:{rng.randint(10, 59)}"
        self.humidity, self.high = rng.randint(21, 78), rng.uniform(1.5, 8)
        self.spot = rng.uniform(0.3, 0.7)

    def device(self, reading: str, strong: bool) -> np.ndarray:
        """The instrument, seen straight on, as a 1000 x 560 RGB picture."""
        c = self.condition
        im = Image.new("RGB", (1000, 560), self.body)
        d = ImageDraw.Draw(im)
        edge = tuple(int(v * 0.55) for v in self.body)
        d.rounded_rectangle((60, 60, 940, 450), 26, fill=edge)
        d.rounded_rectangle((70, 70, 930, 440), 20, fill=self.panel)
        ink = np.array(self.ink, float)
        if c == "lowcontrast":
            ink = np.array(self.panel) + (ink - self.panel) * (0.16 if strong else 0.34)
        ink = tuple(int(v) for v in ink)
        faint = tuple(int(p + (i - p) * 0.5) for p, i in zip(self.panel, self.ink))
        size = {(True, False): 0.45, (True, True): 0.25}.get((c == "small", strong), 1.0)
        size *= 0.62 if c == "othernumbers" else 1.0
        h = 250 * size
        cy = 255 if c != "othernumbers" else 290
        point = {(True, False): 0.6, (True, True): 0.38}.get((c == "point", strong), 1.0)  # a smaller, weaker point
        dot = tuple(int(p + (i - p) * (0.75 if point < 1 else 1)) for p, i in zip(self.panel, ink))
        if self.style == "screen":
            f = ImageFont.truetype(self.font, int(h * 1.28))
            x = 500 - f.getlength(reading) / 2
            for ch in reading:
                if ch == "." and point < 1:
                    r = h * 0.075 * point
                    mid = x + f.getlength(ch) / 2
                    d.ellipse((mid - r, cy + h * 0.46 - 2 * r, mid + r, cy + h * 0.46), fill=dot)
                else:
                    d.text((x, cy + h * 0.46), ch, font=f, fill=ink, anchor="ls")
                x += f.getlength(ch)
            right = x
        else:
            w, step = h * 0.5, h * 0.72
            digits = reading.replace(".", "")
            x = 500 - (len(digits) * step + h * 0.12) / 2 + h * 0.12
            for i, ch in enumerate(digits):
                if self.style == "lcd":  # unlit segments show a little
                    _segments(d, x, cy - h / 2, w, h, "abcdefg", tuple(int(p * 0.95) for p in self.panel))
                _segments(d, x, cy - h / 2, w, h, SEGMENTS[ch], ink)
                x += step
                if i == len(digits) - 2:
                    r = h * 0.055 * point
                    px, py = x - h * 0.13 - h * 0.045, cy + h / 2
                    d.ellipse((px - r, py - r, px + r, py + r), fill=dot)
                    x += h * 0.12
            right = x
        small = ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 44)
        d.text((min(right + 14, 850), cy - h / 2 - 6), "°C", font=small, fill=ink)
        d.text((80, 478), "DIGITAL THERMOMETER", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30),
               fill=tuple(255 - v for v in edge))
        if c == "othernumbers":
            f = ImageFont.truetype(self.font if self.style == "screen" else "C:/Windows/Fonts/consolab.ttf", 74 if strong else 50)
            d.text((95, 84), self.clock, font=f, fill=faint)
            d.text((905, 84), f"{self.humidity}%", font=f, fill=faint, anchor="ra")
            if strong:
                d.text((905, 430), f"MAX {float(reading) + self.high:.1f}", font=f, fill=faint, anchor="rs")
            d.text((640, 478), "TM-902 C2", font=ImageFont.truetype("C:/Windows/Fonts/arial.ttf", 30),
                   fill=tuple(255 - v for v in edge))
        a = np.asarray(im, np.float32)
        if self.style == "led":  # the glow around lit segments
            a = np.minimum(a + 0.7 * cv2.GaussianBlur(a, (0, 0), 14), 255)
        return a

    def frame(self, face: np.ndarray, t: float, strong: bool) -> np.ndarray:
        """`face` filmed by a hand-held camera at time t."""
        c, p = self.condition, self.phase
        sway = [np.sin(t * f + q) for f, q in zip((0.9, 1.3, 2.1, 0.7, 3.7, 4.3), p)]
        angle = np.radians(self.angle + 0.5 * sway[2] + ((18 if strong else 9) if c == "tilt" else 0))
        k = 1.05 + 0.012 * sway[3]
        cx, cy = W / 2 + 7 * sway[0] + 1.2 * sway[4], H / 2 + 10 + 5 * sway[1] + 1.2 * sway[5]
        corners = np.float32([(-500, -280), (500, -280), (500, 280), (-500, 280)]) * k
        turn = np.float32([[np.cos(angle), np.sin(angle)], [-np.sin(angle), np.cos(angle)]])
        corners = corners @ turn
        if c == "tilt":  # seen from the side as well
            corners[:, 0] *= 0.8 if strong else 0.9
            corners[1:3, 1] *= 0.62 if strong else 0.8
        m = cv2.getPerspectiveTransform(np.float32([(0, 0), (1000, 0), (1000, 560), (0, 560)]), np.float32(corners + (cx, cy)))
        shot = cv2.warpPerspective(face, m, (W, H), flags=cv2.INTER_AREA)
        mask = cv2.warpPerspective(np.ones(face.shape[:2], np.float32), m, (W, H))[..., None]
        low = cv2.resize(mask, (W // 8, H // 8), interpolation=cv2.INTER_AREA)
        shadow = cv2.resize(cv2.GaussianBlur(np.roll(low, (2, 1), (0, 1)), (0, 0), 2), (W, H))[..., None]
        a = self.table * (1 - 0.45 * shadow) * (1 - mask) + shot * mask
        a *= self.light
        if c == "glare":  # a window or lamp mirrored in the glass, moving slowly over the digits
            gx = float(W * (self.spot + 0.16 * np.sin(t * 0.5 + p[0])))  # float: a numpy one makes it all 64-bit
            yy, xx = np.ogrid[0:H, 0:W]
            yy, xx = yy.astype(np.float32), xx.astype(np.float32)
            across = np.square(((xx - gx) + 0.5 * (yy - H / 2)) / (95 if strong else 70))
            band = np.exp(-across * across)
            spot = np.exp(-np.square((xx - gx - 90) / 170)) * np.exp(-np.square((yy - H / 2 + 30) / 120))
            a += (((215 if strong else 110) * band + (90 if strong else 60) * spot) * mask[..., 0])[..., None]
        soft = {(True, False): 6.0, (True, True): 11.0}.get((c == "blur", strong), 0.8)
        a = cv2.GaussianBlur(a, (0, 0), soft)
        grain = 4.0
        if c == "lowlight":
            a *= 0.16 if strong else 0.32
            grain = 11.0 if strong else 8.0
        y, x = self.np.integers(0, H), self.np.integers(0, W)
        a += grain * self.noise[y:y + H, x:x + W]
        return np.clip(a, 0, 255).astype(np.uint8)


def make(name: str, which: str, out: Path, seconds: int) -> Path:
    look = Look(name, which)
    truth = readings(look.rng, seconds, look.condition)
    fade = 0.28 if look.condition == "changing" else 0.05  # seconds a change takes on the display
    encode = ["-crf", "20"]
    if look.condition == "compressed":  # what a messaging app does to a clip: small, then far too few bits
        encode = ["-vf", "scale=480:-2,scale=1280:720", "-crf", "38"]
    video = out / f"{name}.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", *encode, "-c:v", "libx264", "-threads", "1", "-pix_fmt", "yuv420p",
                           str(video)], stdin=subprocess.PIPE)
    faces: dict = {}
    now = 0
    for n in range(seconds * FPS):
        t = n / FPS
        strong = t >= seconds / 2
        while now + 1 < len(truth) and truth[now + 1][0] <= t:
            now += 1
        for i in (now - 1, now, now + 1):
            if 0 <= i < len(truth) and (i, strong) not in faces:
                faces[i, strong] = look.device(truth[i][1], strong)
        face = faces[now, strong]
        # a change is centred on its time in the .csv: before it the old value is the stronger one, after it the new
        for i, at in ((now, truth[now][0]), (now + 1, truth[now + 1][0] if now + 1 < len(truth) else 1e9)):
            if i and abs(t - at) < fade / 2:
                k = (t - at) / fade + 0.5
                face = faces.setdefault((i - 1, strong), look.device(truth[i - 1][1], strong)) * (1 - k) + faces[i, strong] * k
        ff.stdin.write(look.frame(face, t, strong).tobytes())
        faces = {key: v for key, v in faces.items() if key[0] >= now - 1}
    ff.stdin.close()
    if ff.wait():
        raise RuntimeError(f"ffmpeg failed on {name}")
    with open(out / f"{name}.csv", "w", newline="", encoding="utf-8") as f:
        # from the first frame that shows it, so a second never counts a value that only its successor shows
        csv.writer(f).writerows([("time_s", "reading"), *((round(math.ceil(t * FPS) / FPS, 3), v) for t, v in truth), (seconds, "")])
    return video


def main() -> None:
    a = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    a.add_argument("out", type=Path)
    a.add_argument("--set", choices=list(FONTS), default="work")
    a.add_argument("--only", nargs="+", choices=NAMES, default=NAMES, metavar="NAME")
    a.add_argument("--seconds", type=int, default=32)
    args = a.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ProcessPoolExecutor(4) as pool:
        for video in pool.map(make, args.only, [args.set] * 99, [args.out] * 99, [args.seconds] * 99):
            print(video, flush=True)


if __name__ == "__main__":
    main()
