# yt-notes — Tasks

**Status:** Approved (2026-12-05), in progress
**Phase:** 3 of 3 (Requirements → Design → Development)
**Implements:** `specs/design.md` (approved 2026-12-05)
**Last updated:** 2026-12-05

---

Tasks are done in order. Each one ends at a **checkpoint**: something you can run or see before we move on.
`Req` refers to the requirement IDs in `requirements.md`. `§` refers to sections of `design.md`.

## Milestone 1 — Foundation

- [x] **T1. Project setup**
  - Create the folders from §2, plus `requirements.txt`, `.gitignore` (ignores `output/`), `git init`, and an empty `yt_notes/__init__.py`.
  - `pip install -r requirements.txt` (yt-dlp, opencv-python, numpy, jinja2, pytest).
  - *Checkpoint:* `python -c "import yt_dlp, cv2, numpy, jinja2"` runs without errors.
  - Req: N1, N8

- [x] **T2. `models.py` + `workspace.py`**
  - `TranscriptLine` and `Segment` dataclasses (§3).
  - `Workspace`: `path`, `has`, `save_json`, `load_json`, `.tmp` then rename for safe writes, and `--force` cleanup (§4.1, §9).
  - *Checkpoint:* unit tests for the JSON round-trip and `has()`.
  - Req: R8.1, N6

## Milestone 2 — Download and transcript

- [x] **T3. `Downloader`**
  - `fetch_meta` (rejects playlists, private and live videos; warns over 120 min), `download_video` (≤1080p MP4), `download_captions` (English json3: manual first, then auto) (§4.2).
  - *Checkpoint:* run on a real short video; `video.mp4`, `meta.json` and `captions.en.json3` appear in `output/<id>/`.
  - Req: R1.1–R1.3, R2.1

- [x] **T4. `AudioProcessor`: captions path**
  - `_parse_json3`, `_clean`, `find_pauses`, `get_transcript` (§4.3).
  - *Checkpoint:* unit tests on a small sample json3 file; real run writes `transcript.json` with no duplicate lines.
  - Req: R2.1–R2.3, R4.2

- [x] **T5. `AudioProcessor`: Whisper fallback**
  - ffmpeg extracts WAV, then faster-whisper (`small.en`, int8) transcribes it with progress. The import is lazy, with a clear error if it isn't installed (§4.3, §9).
  - *Checkpoint:* run on a video without captions and get `transcript.json` with source = `whisper`.
  - Req: R2.1, N3

## Milestone 3 — Screenshots (core logic)

- [x] **T6. `VideoProcessor`: change scores**
  - ffmpeg pipe at 2 fps, 320 px, grayscale, into numpy; `_cell_changes`, `_static_mask`, `_is_scroll`; cache to `scores.npy`; progress output (§4.4, §5.1).
  - *Checkpoint:* a 10-min video scores in under 1 min; `scores.npy` is saved; a re-run skips this stage.
  - Req: R3.1, R3.2, R8.2, R8.3

- [x] **T7. `VideoProcessor`: cuts and capture moments**
  - `ShotFinder` (distinct settled screens: build, revisit, moved canvas), `find_cuts` (one per shot, max gap, density cap) and `pick_captures` (§4.4b, §5.2b–§5.4).
  - *Checkpoint:* unit tests on synthetic slides and shots cover each rule.
  - Req: R3.3–R3.5

- [x] **T8. `VideoProcessor`: screenshots, duplicates, debug chart**
  - `grab_frame` (full-res JPEG, 1280 px, q80), `is_duplicate`, `save_debug_chart` (§4.4, §5.5, §5.6).
  - *Checkpoint:* `frames/*.jpg` look sharp and settled; `debug/scores.png` shows the cut and capture markers.
  - Req: R3.3, R3.6, N4

## Milestone 4 — Segments and HTML

- [x] **T9. `SegmentBuilder`**
  - `build`, `_snap` (±3 s to a pause; text boundary only), `_assign`, `save` (§4.5).
  - *Checkpoint:* unit tests check every line is assigned exactly once and no sentence is split; `segments.json` is written.
  - Req: R4.1, R4.2, R6.1

- [x] **T10. `HtmlRenderer` + template (base notes)**
  - Jinja2 template from the §7 mock-up: header, segment cards, YouTube time links, embedded images, light/dark theme, click-to-zoom.
  - *Checkpoint:* `notes.html` opens offline in a browser and timestamps jump to the right moment.
  - Req: R5.1–R5.3

- [x] **T11. `main.py` CLI**
  - `run` and `render` commands with flags `--density --min-show --max-gap --out --force --debug`; stage progress `[n/5]`; friendly error exits (§8, §9).
  - *Checkpoint:* `python main.py run <url>` does everything end to end; interrupting and re-running resumes.
  - Req: R1.1, R6.3, R8.1, R8.2

## Milestone 5 — AI layer (hybrid)

- [x] **T12. Enrichment support in `HtmlRenderer`**
  - `_load_enrichment` with the validation rules (§6.2); template adds TL;DR, takeaways, table of contents, chapters, headings, **Notes / Transcript tabs** (`_format_notes` for bullets, bold, code), and code blocks with copy buttons, with AI labels and styling (§7).
  - *Checkpoint:* unit tests for valid, partial and bad enrichment; rendering with a hand-made sample file looks right.
  - Req: R6.2, R6.4, R7.1–R7.5, R7.7

- [x] **T13. `ENRICH.md`**
  - Step-by-step instructions for Claude: batches of about 15, save after each batch, rules for code, rewritten notes (rephrase only, R7.7), headings and chapters, then the final render command (§6.1, §6.3).
  - *Checkpoint:* Claude enriches the test video by following only `ENRICH.md`.
  - Req: R7.1–R7.7

## Milestone 6 — Validation and tuning

- [x] **T14. End-to-end runs and tuning**
  - Three real videos: about 10 min with captions; one without captions; about 2 h (§10).
  - Use `--debug` charts to tune the thresholds in §5.
  - *Checkpoint:* 5–10 screenshots per 10 min on the medium preset; no blurred or mid-scroll frames; the 2 h video processes in about 10 min (excluding download); HTML ≤ 25 MB.
  - Req: R3.4, N3, N4
  - *Results (2026-12-05):*
    - 11-min video (9Ek2cvIHq1c, Tamil original with English dub, no usable English captions): Whisper on GPU 37 s; 12 screenshots; full run 77 s.
    - 110-min video (S2vUYLVJA-E, English, 20 dubbed audio tracks): full run 5 min 56 s, of which download about 2 min 50 s, scene scan 2 min 47 s, screenshots 17 s; 72 screenshots (6.5 per 10 min); HTML 6.8 MB.
    - Screenshots settled on both; webcam overlay ignored; no thresholds needed changing.
    - Fixes found: original-language check used caption tracks and misfired on dubbed English videos (now uses yt-dlp's `language`); chart minute labels overlapped on long videos.
    - Slide check on the 110-min video (47 numbered slides): the major-change rule missed 11 slides (same template, only text changed; short slides under the 30 s gap). Replaced by `ShotFinder` (§5.2b) with a minimum time on screen instead of a minimum gap. Then all slides were captured, but the whiteboard part gave 46 shots of one panned/zoomed drawing; the moved-canvas rule cut that to about 20. Result: 67 sections (6.1 per 10 min), full run 3 min 36 s after the download.

- [x] **T15. README**
  - Install, usage, the enrichment step, and troubleshooting.
  - *Checkpoint:* a fresh reader can run the tool using only the README.

## What I need from you during development
- **At T3:** a short coding-video URL (about 10 min) to test with.
- **At T14:** one video with no captions and one long video (about 2 h).
- **At each milestone:** a quick look at the checkpoint result before I continue.

## Approval
- [x] Tasks approved by user (2026-12-05) → start T1
