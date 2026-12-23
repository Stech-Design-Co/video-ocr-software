# Checking that a change did not make reading worse

For development. You need the source, the models, an NVIDIA card with nothing else running on it, and `ffmpeg`.

## One command

```
python tools/benchmark.py
```

It takes about ten minutes. It draws six short test videos whose true readings are known, scans them with the code in this checkout, and prints a score.
It fails (exit code 1) if there are fewer right readings than in `tools/benchmark_baseline.json`, or more wrong readings that
nothing flagged. The same code reads the same video the same way every time, so any difference comes from the change.

After a change that is meant to read differently, look at the score, then save it as the new baseline with
`--save-baseline`. The baseline holds for one computer: on another one, save a new one first.

## The full set

```
python tools/make_videos.py clips
python tools/benchmark.py --clips clips results
```

25 clips: a plain display, and eleven difficulties one at a time (glare, blur, tilt, low light, low contrast, small digits, a
minus sign, a weak decimal point, digits caught while changing, other numbers in view, heavy compression), each on a
seven-segment LCD and on a colour screen, plus one LED display. The first half of a clip is mild, the second half strong.
`make_videos.py clips2 --set aside` draws a second set with other fonts, colours and numbers. Try ideas on the first set, and
use the second one only once, to confirm.

## A real video

```
python tools/scan.py results VIDEO
python tools/scorer.py results/RUN TRUTH --list
```

`TRUTH` is a folder with a hand-checked spreadsheet, or a `.csv` with the columns `time_s,reading`: one row per change, from when the value shows,
and a last row with the end of the video and an empty reading. One sample per second is scored: the first.
Without arguments, `scorer.py` only scores old readings saved in the hand-checked spreadsheets. That does not test the app.

## Reading the score

| | |
|---|---|
| right | The reading is a value that was on the display in that second. |
| flagged | Right, but marked for a look: a false alarm. |
| wrong | Another value. |
| UNFLAGGED | Wrong, and nothing marked it. The number that matters most. |
| missed | No usable reading. The quick check also fails when more of these are not flagged. |

The made-up videos are not real footage. They show which conditions cause trouble and whether a change helps. They do not say
how often the app is right on your own videos.
