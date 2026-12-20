# Queue

What's next, in order. One heavy job at a time on the laptop (GPU runs alone).

1. v9.5.0 committed (80a96a1) and tagged, not pushed. `lab-data/scratch/gpu-check/` deleted on Sid's OK.
2. v9.5.5: own app window, no terminal, folder Browse buttons and full paths. Built and checked
   (window opens in ~3 s, app in ~15 s, quits with its window, scan works in the windowed exe).
3. After v9.5.5: OCR-specific models through the bench; v10 native UI; professor's samples; Mac/ARC delivery.

## Later
- IMG_7448 / IMG_7449 score 21% / 48-53%, misses off by 0.1-0.3 on a display that changes every second and
  unflagged. Same before this build, and the 2026-12-19 bench (state.md) puts this down to truth timing (the
  validated value comes from another moment in the second), not misreads. Score these clips within 1 s.
- UI smoke test (`tests/test_app.py`) checks the page builds and hides containers with the `off` class;
  clicking through pages and Review is still by hand.
- The Live table fills only when a scan finishes (it reads the spreadsheet). Filling it per reading needs the
  reads streamed to the UI; titled "filled in when the scan finishes" until then.
- Review thumbnails for ~200 rows take a few seconds after each sort or filter change.

## Done 2026-12-19 (exe checks for v9.5.0)
- Kill-and-resume PASS (no server left, cached reads reused, 85.7%).
- Pages: first load showed all pages stacked (`visible="hidden"` on a column hides nothing at build time);
  now containers hide with the `off` class. Checked on first load and in mixed page orders, source and exe.
- Review on a scratch copy: Flagged only, Sort by Conf, Reverse, frame preview, a correction saved into the
  copy's spreadsheet in its own column; the original run is unchanged.
- Exe from a fresh folder with Python off PATH: self-test Ready once Settings points at the models; folders
  persist over a reload; IMG_7449 scanned at ~2.0 s per frame read (same as run2), 7:38 with second opinion.
- The bundled server now stops after each scan (it held 7.5 GB of VRAM while idle); checked 0 MiB after a run.
- Repo `ui_settings.json` from testing removed.
