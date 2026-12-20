# v10 native UI: decisions so far

Toolkit open: PySide6, or a C# front end that only collects settings and shows results,
talking to the Python backend over a small local interface.

Layout: window with a sidebar (Run, Reading, Validation, Models, Past runs). The sidebar
footer always shows the GPU, reader and judge in use.

Run page:
- video picker, Run, progress with time left, counts (read, flagged, lowest confidence).
- Live readings table, flagged rows tinted, a frame icon per row opens the frame the model read.
  The table folds away; the folded/open choice persists between launches.
- Run log, Cancel, Open spreadsheet, Open run folder (no download step: it is a desktop app).

Output: a fixed output folder (set once in settings). Each run gets its own folder named after
the video, and the spreadsheet carries the video name plus a suffix (date-time, model), so sheets
from queued runs never collide when copied out together.

Before building: review the current Gradio UI control by control; the native UI copies its controls.

Review page (asked 2026-12-19): one row per reading, `t | frame | model reading | confidence |
flags | correction`. Sort by time or filter to flagged rows (and by flag type). The frame sits
beside the data so a person can check it and type a correction.
- Corrections go in their own column and the model reading stays as read ("readings are
  evidence": a person corrects, the app never does). The sheet then has both values.
- A reviewed sheet has the same shape as a validated truth sheet, so corrections can feed the
  scorer and the bench.
- May ship in Gradio first (wrapped in its own window) if that is faster; keep it simple.

Theme: dark by default, with a light toggle the app remembers.

Layout revised 2026-12-19 (supersedes the five-page sidebar above). Aim: usable with no lesson.
Three pages only:
- Scan a video: drop videos, reading format, the three checks (second opinion, sudden jumps,
  allowed range), everything else under one folded "Advanced settings" (models, frames per second,
  frame pick, filter, jump sensitivity, models folder and download, remote endpoint). One Start button.
- Live progress: what the old Run page showed; Start jumps here, and it links to Review when done.
- Review: as above; click any column header to sort (again to reverse), "Flagged only" checkbox.
Mock: design/ui-mock.html.

Revision 2 (2026-12-19):
- Palette (dark): background #191919, cards #1F1F1F, lighter grey #303030 (inputs, lines,
  selected tab), blue #517DD9 (actions, progress, corrections), yellow #E9B545 (flags),
  red #C24944 (cancel, remove, missing). Light theme kept as an option in Settings.
- "Review results" (renamed). Shows this session's scan; with none, the latest results already in
  the output folder (with a note saying so); with nothing there, "Nothing to see here!" and a
  button back to Scan a video.
- Sidebar foot: GPU, version tag, Settings button. Settings dialog: input folder (where Browse
  starts), output folder, model storage folder, model download/remove, remote endpoint, theme.
- Scan page extras fold under "More options" (not "Advanced"): they are ordinary settings,
  just hidden by default so the page isn't overwhelming.
