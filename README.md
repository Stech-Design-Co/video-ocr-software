# Video OCR

A Windows app that watches a video of a digital display, reads the number on it, and puts every reading in a spreadsheet. It runs AI models on your own computer, so your videos never have to leave it.

I made it for a thermometer display in lab videos, but nothing in it is specific to temperature. If it has a digital readout, like a scale, a multimeter or a counter, you can tell the app what the number should look like and try it. I've only used it on standard LCD displays so far, like the one on a FLIR thermal camera. I haven't tested it on a 7-segment display, so your mileage may vary.

**[Download the latest version](https://github.com/Stech-Design-Co/video-ocr-software/releases/latest)** · [How to use it](docs/usage.md) · [What changed](docs/changelog.md)

## Why

One of my tasks in the lab I work in was to go through videos second by second and type the number on the display into a spreadsheet. It's boring, it's tedious, and it's not even that accurate, because after a few hundred frames you're going to mistype something.

I figured there had to be a better way to do it, and there was. But for lab data, a fast answer isn't worth much if you can't trust it, so most of the work went into making it easy to check:

- **Two models read every frame.** The second one is a different model, and if they disagree, that reading gets flagged.
- **Doubtful readings are flagged, never changed.** The app doesn't correct, smooth or drop anything. An odd number might be a misread, or it might be what actually happened, and that's for you to decide.
- **Every reading keeps its frame.** You can look at exactly what the model saw next to what it read, and type a correction if it's wrong. Corrections go in their own column, so the original reading is still there.
- **Confidence is measured.** It comes from the model's own probabilities for each digit, not from asking the AI how sure it is. If it can't be measured, it says `N/A`.
- **Same frame, same reading.** Run the same video with the same settings on the same computer, and you should get the same numbers.

## What you need

- **Windows 10 or 11.** I've only tested it on 11.
- **An NVIDIA graphics card with about 10 GB of memory** for the default models. Other cards might work, but I haven't been able to try one.
- **About 25 GB of free space** if you download all three models. You need at least two of them for the second opinion.

You need the internet to download the app and the models. After that it works offline, unless you choose to connect it to a model server somewhere else.

On my laptop (a 2025 Zephyrus G16 with a 12 GB RTX 5070 Ti), a 40-second video takes a little over a minute and a 97-second one takes about two and a half, reading one frame per second with both models.

## Getting started

1. Download the zip from the [Releases page](https://github.com/Stech-Design-Co/video-ocr-software/releases/latest), unzip it, and keep everything in the `VideoOCR` folder together.
2. Run `VideoOCR.exe`. Windows might warn you about it the first time, since the app isn't code-signed.
3. Open **Settings**, choose your folders, and download the models.
4. Crop the video down to the display before you scan it. The app can't crop videos yet.

The [usage guide](docs/usage.md) covers the rest, including every setting and what's in the spreadsheet.

## Limitations

- **Fast-changing displays:** if the number changes every second, a reading can be off by a fraction of a second from the one you'd have picked by hand, and that won't be flagged.
- **Blurry or overexposed frames** can lose the decimal point. The ones I've seen were all flagged, but check for them.
- **It's only been tested on my laptop.** If something doesn't work on yours, please open an issue. I'd greatly appreciate the help.

## AI Use Disclosure

I am a mechanical engineering student, I am not a software developer and I do not have the software development technical know-how to build something like this on my own. I got sick of reading numbers off of videos one second at a time, and decided to take things into my own hands.

While I have decent general and technical knowledge to understand what I'm doing, that doesn't extend to writing code, especially not at the level this app requires. I worked with Claude Code to build this app, working closely to ensure that I can deliver a quality final product that could be of value to people, rather than adding to the growing pile of AI-slop on the internet. Claude also helps write the documentation, including this README.

AI can be a great tool to bring ideas to life, I know I've had many. But using AI doesn't excuse me from putting in care and diligence in whatever I make. Because if something is worth doing at all, then it's worth doing well.

There may still be glitches I haven't caught, and I would greatly appreciate any help in finding them.

## Versions

| Version | Status | What it was |
|---|---|---|
| `v10.0.0` | Current | A real Windows app, with the same reading engine as v9.5.9 |
| `v9.5.9` | Pre-release | Faster scans and fixes |
| `v9.5.6` | Older | Ran its own models, in a browser-style window |
| `v9.0.0` | Older | The first version that worked start to finish, needed LM Studio |

There were eight versions before that, and the [version history](docs/lineage.md) has the whole story. `main` is where I'm working, so use a release if you want something that's been tested. The source and usage guide for any version are at its tag.

## License

No license yet; all rights reserved until one is chosen.
