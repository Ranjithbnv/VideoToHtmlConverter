# yt-notes — Design Spec

**Status:** Approved (2026-12-05)
**Phase:** 2 of 3 (Requirements → Design → Development)
**Implements:** `specs/requirements.md` (approved 2026-12-05)
**Last updated:** 2026-12-05

---

## 1. Overview

```
 YouTube URL
     │
     ▼
┌────────────┐   video.mp4, captions.json3, meta.json
│ Downloader │──────────────────────────────────────────┐
└────────────┘                                          │
     │                                                  │
     ├──────────────────────┐                           │
     ▼                      ▼                           │
┌──────────────┐     ┌──────────────┐                   │
│ VideoProcessor│     │ AudioProcessor│                  │
│ scenes +      │     │ transcript +  │                  │
│ screenshots   │     │ speech pauses │                  │
└──────────────┘     └──────────────┘                   │
     │ cuts, capture times  │ lines, pauses             │
     └──────────┬───────────┘                           │
                ▼                                       │
        ┌────────────────┐   segments.json ──► Claude (hybrid AI step)
        │ SegmentBuilder │                         │
        └────────────────┘                         ▼
                │                           enrichment.json
                ▼                                  │
        ┌──────────────┐ ◄─────────────────────────┘
        │ HtmlRenderer │──► <title>.html
        └──────────────┘
```

Two commands:

| Command | What it does |
|---|---|
| `python main.py run <url>` | Download → analyse → build segments → render base notes |
| `python main.py render <output/video-id>` | Re-render HTML from saved data (picks up `enrichment.json` if present) |

## 2. Project layout

```
youtube to html Converter/
├── main.py              # CLI entry: parses args, runs the pipeline
├── yt_notes/
│   ├── __init__.py
│   ├── models.py        # TranscriptLine, Segment (dataclasses)
│   ├── workspace.py     # Workspace: folder paths, cache checks, JSON helpers
│   ├── downloader.py    # Downloader: yt-dlp (video, captions, metadata)
│   ├── video.py         # VideoProcessor: ALL video/frame work
│   ├── audio.py         # AudioProcessor: ALL transcript/audio work
│   ├── segments.py      # SegmentBuilder: joins video cuts + transcript
│   ├── renderer.py      # HtmlRenderer: Jinja2 → single HTML file
│   └── templates/
│       └── notes.html.j2
├── tests/               # pytest, pure-logic tests only
├── ENRICH.md            # Instructions Claude follows for the AI step
├── requirements.txt     # yt-dlp, opencv-python, numpy, jinja2 (+ optional faster-whisper)
├── specs/               # requirements.md, design.md, tasks.md
└── output/<title> [<id>]/  # one folder per video (git-ignored)
```

**Code style rules (N8):**
- One class per file, short methods (aim ≤ 20 lines), one job per method.
- Plain classes and `@dataclass` only: no inheritance, no abstract bases, no plugins.
- Settings passed in through the constructor, with sensible defaults.
- Target size: about 700 lines of Python in total, excluding tests.

## 3. Data models (`models.py`)

```python
@dataclass
class TranscriptLine:
    start: float      # seconds
    end: float
    text: str

@dataclass
class Segment:
    id: int
    start: float      # seconds, segment start
    end: float        # seconds, segment end
    capture: float    # seconds, when the screenshot was taken
    image: str        # relative path, e.g. "frames/007.jpg"
    text: str = ""    # exact transcript for this segment
```

## 4. Classes

### 4.1 `Workspace` — folders and caching
Every file for one video lives in `output/<title> [<id>]/`, named after the video so it is easy to find (added 2026-12-05). A re-run finds the folder by its id, even if the title changed. A stage counts as **done** if its output file exists, which is how resume works (R8.1). `--force` deletes the cached files and starts again.

| Method | Purpose |
|---|---|
| `path(name)` | Full path of a file in the video folder |
| `has(name)` | True if the file exists (stage done) |
| `save_json(name, data)` / `load_json(name)` | JSON helpers |

| Stage | Output file(s) |
|---|---|
| Download | `video.mp4`, `meta.json`, `captions.en.json3` (if available) |
| Transcript | `transcript.json` |
| Scene scores | `scores.npy` |
| Segments | `segments.json`, `frames/*.jpg` |
| Render | `<title>.html` |

### 4.2 `Downloader` — yt-dlp wrapper
| Method | Purpose |
|---|---|
| `fetch_meta(url)` | Title, channel, duration, id. Rejects playlists, private and live videos (R1.2) and warns if longer than 120 min (R1.3) |
| `download_video()` | Best MP4 up to **1080p**, so code is readable when captured |
| `download_captions()` | English manual captions, else auto captions, in **json3** format |

**English only (R2.4, R2.5):** the format picks the English audio track when there are several (`ba[language^=en]`). If the auto-captions include an original track in another language (such as `ta-orig`), the English captions are translations, so none are used and the transcript comes from Whisper on the English audio.

json3 is used instead of VTT because YouTube's auto-generated VTT repeats lines as they "roll", while json3 gives clean timed events (R2.2).

### 4.3 `AudioProcessor` — transcript and pauses
| Method | Purpose |
|---|---|
| `get_transcript()` | Captions if present, else Whisper. Returns `list[TranscriptLine]` and the source name (R2.1, R2.3) |
| `_parse_json3(path)` | Turn caption events into lines |
| `_clean(lines)` | Drop empty lines and exact repeats, join fragments shorter than about 1 s. **Words are never changed** (R2.2) |
| `_transcribe_whisper()` | ffmpeg extracts 16 kHz mono WAV, then faster-whisper (`small.en`) transcribes it with a progress bar: on an NVIDIA GPU (float16, needs `nvidia-cublas-cu12`) if one works, else on the CPU (int8). The GPU took 37 s instead of 4 min 17 s for an 11-min video. Imported only when needed (optional dependency) |
| `find_pauses(lines)` | Gaps ≥ 0.6 s between lines, used to avoid cutting sentences (R4.2) |

### 4.4 `VideoProcessor` — scenes and screenshots
All frame work lives here. It is the heart of the tool, explained in section 5.

| Method | Purpose |
|---|---|
| `analyse()` | Reads a 2 fps, 320 px-wide grayscale stream through an ffmpeg pipe into numpy. Computes a change score per frame and keeps one thumbnail per second for `ShotFinder`. Caches `scores.npy` and `shots.json` (R8.3) |
| `_cell_changes(prev, cur)` | 16×9 grid, returns which cells changed |
| `_static_mask(changes)` | Cells changing more than 50% of the time (webcam, clock), excluded from scores |
| `_is_scroll(prev, cur)` | OpenCV `phaseCorrelate`: True if the frame is the previous one shifted vertically by less than half the screen |
| `find_cuts(scores, shots)` | One cut per shot, then the density rules (5.3) |
| `pick_captures(scores, shots, cuts)` | Each segment's last shot capture, else `pick_capture` (5.4) |
| `pick_capture(start, end)` | Last settled moment inside the segment (5.4) |
| `grab_frame(t, path)` | ffmpeg `-ss t` on the **full-res** video, saves a JPEG 1280 px wide at quality 80 (N4) |
| `is_duplicate(a, b)` | Low-res frame difference below a threshold (R3.6) |
| `save_debug_chart()` | `--debug` only: draws the score timeline with cut and capture markers as a PNG using OpenCV (no extra dependency) |

### 4.4b `ShotFinder` — distinct screens (`yt_notes/shots.py`)
| Method | Purpose |
|---|---|
| `find(thumbs, ignore)` | One shot per distinct settled screen (5.2). Webcam cells are blanked first |
| `_screens(thumbs)` | Stretches that stay still for at least `min_show` seconds |
| `_kept(a, b)` | Share of a's content cells (Canny edges, aligned with `phaseCorrelate`) still present in b: build test and novelty |
| `_moved_view(a, b)` | ORB features: b is a's canvas panned or zoomed (≥ 30 matches fitting one non-zero shift/zoom, spread over ≥ 10% of a's content cells) |

### 4.5 `SegmentBuilder` — joining video and transcript
| Method | Purpose |
|---|---|
| `build(cuts, captures, lines, pauses)` | Creates the `Segment` list |
| `_snap(cut, pauses)` | Moves a **text** boundary to the nearest pause within ±3 s. The screenshot does not move (R4.2) |
| `_assign(lines, segments)` | Each line goes to the segment containing its start time (R4.1) |
| `save()` | Writes `segments.json` (R6.1) |

### 4.6 `HtmlRenderer` — the output page
| Method | Purpose |
|---|---|
| `render(meta, segments, enrichment)` | Fills the Jinja2 template and writes `<title>.html` |
| `_embed(image_path)` | Converts a JPEG to a `data:` URI so the page is self-contained (R5.1) |
| `_load_enrichment()` | Reads and validates `enrichment.json`. Bad fields cause a warning and are skipped, never a crash (R6.2) |
| `_yt_link(t)` | `https://youtu.be/<id>?t=<seconds>` (R5.2) |

## 5. Screenshot selection algorithm (R3)

### 5.1 Change score per frame
1. Downscale to 320 px wide grayscale at 2 fps. A 120-minute video gives about 14,400 frames.
2. Split each frame into a 16×9 grid of cells. A cell **changed** if its mean absolute pixel difference from the previous frame is above 12 (on a 0–255 scale).
3. Leave out the cells found by `_static_mask` (webcam overlay, clock).
4. `score = changed cells / counted cells`, a number from 0.0 to 1.0.
5. If `score ≥ 0.5` and `_is_scroll` is True, lower the score to 0.1. A small scroll counts as a minor change. A shift of more than half the screen keeps its full score.

### 5.2 Classifying moments
| Score | Meaning |
|---|---|
| `< 0.02` | Still |
| `0.02 – 0.5` | Minor (typing, cursor, popup) |
| `≥ 0.5` | **Major** (new file, app, terminal, slide) |

**Settled** = at least 3 consecutive frames (1.5 s) that are still.

### 5.2b Shots: distinct settled screens (`ShotFinder`)
Major-change scores alone miss new slides on the same template (only the text changes) and over-count drawings. So shots work on one thumbnail per second:
1. A **settled screen** is a stretch where the picture stays still (< 2% of cells change per second); settled moments within 5% of each other are the same screen. Screens shown less than `min_show` seconds are ignored.
2. Each screen is compared with the previous shot:
   - **Build or near-duplicate:** ≥ 95% of the previous content is still there, or < 8% of cells differ. The shot is replaced by the fuller screen.
   - **Revisit:** it matches an earlier shot. Its time joins the previous shot; the picture is unchanged.
   - **Moved canvas:** the same whiteboard panned or zoomed (`_moved_view`). The shot takes the latest view, until the shot is `max_gap` seconds long. Shared fixed elements (logo, phone mockup, app toolbar) match without moving, so different slides never merge this way.
   - Otherwise a **new shot**, with novelty = 1 − share of the previous content kept.
3. Tested on a 110-min talk: all 47 slides captured; the 46-min whiteboard part went from 46 to about 20 shots; 67 sections in total.

### 5.3 Finding cuts (density rules)
| Preset | Max screenshots per 10 min | min show | max gap |
|---|---|---|---|
| `low` | 4 | 20 s | 300 s |
| `medium` **(default)** | 7 | 10 s | 180 s |
| `high` | 12 | 6 s | 90 s |

1. Each shot's start is a cut (except those within `min show` of either end).
2. If two cuts are more than **max gap** apart, add a cut at the highest-scoring minor change in that stretch, and repeat until no gap is too long.
3. If there are more cuts than the preset allows, drop the least new first (filler cuts count as novelty 0).

### 5.4 Choosing the capture moment
For a segment `[start, end)`:
1. Find settled runs that lie entirely inside the segment.
2. Capture at the **middle of the last settled run**, so typed code is complete.
3. If there is no settled run, capture the frame with the lowest score in the last 30% of the segment.

### 5.5 Removing duplicates
After capturing, compare each capture with the previous one at low resolution. If they are almost the same (for example, the presenter left a screen and came back), merge the segment into the previous one (R3.6).

### 5.6 Tuning
All thresholds are constructor arguments with the defaults above. `--debug` writes `debug/scores.png` so they can be tuned against real videos.

## 6. Hybrid AI step

### 6.1 Workflow
1. The user runs `python main.py run <url>`. Base `<title>.html` and `segments.json` are ready.
2. The user asks Claude in Claude Code: *"enrich output/<title> [<id>]"*.
3. Claude follows `ENRICH.md`:
   - Reads `segments.json` and looks at the screenshots in **batches of about 15 segments** (R7.6).
   - Writes each segment's `heading`, `summary` and `code` into `enrichment.json` as it goes, so progress is saved after every batch.
   - Finally reads all the headings and summaries and writes `chapters`, `tldr` and `takeaways`.
   - Runs `python main.py render "output/<title> [<id>]"`.
4. The user opens the enriched `<title>.html`.

### 6.2 `enrichment.json` schema
```json
{
  "version": 1,
  "tldr": "2-4 sentences: what the video teaches",
  "takeaways": ["Gotcha or key step", "..."],
  "chapters": [
    { "title": "Project setup", "start_segment": 1 },
    { "title": "Writing the API", "start_segment": 6 }
  ],
  "segments": {
    "1": {
      "heading": "Creating a virtual environment",
      "notes": "Rewritten explanation. Blank line = new paragraph; \"- \" = bullet; **bold**; `code`.",
      "code": [ { "lang": "bash", "text": "python -m venv .venv" } ]
    }
  }
}
```
**Validation rules:**
- Every field is optional.
- Unknown segment ids are ignored with a warning.
- Chapters must have `start_segment` values in ascending order. If not, chapters are ignored with a warning.
- Text is HTML-escaped by Jinja2 autoescape.
- `notes` uses a small, safe formatting subset: the text is HTML-escaped first, then only paragraphs, `- ` bullets, `**bold**`, `*italic*` and `` `code` `` are turned into HTML (bold and italic never apply inside code) (about 15 lines in `HtmlRenderer._format_notes`). Anything else shows as plain text.

### 6.3 Rules in `ENRICH.md` for Claude
- `code` only contains text **visible in the screenshot**. If text is unreadable, skip it and never guess (R7.2).
- `notes` rewrites what the presenter says in the segment, in their own teaching voice, at about 60–80% of the transcript's length; the previous and next segments are read for context; the screenshot is for spelling, code and context (R7.1, R7.7). Rephrase only: no new facts, opinions or advice; keep terms, names, numbers and commands exact; drop chatter. Bullets for lists of steps or components.
- Headings are 3–7 words. Chapters are 3–10 per video.

## 7. HTML page design (R5, R7)

```
┌──────────────────────────────────────────────────────────────┐
│ Build a REST API with FastAPI                                 │
│ Channel · 1:42:10 · youtube.com/… · captions: auto · 2026-12-05│
├───────────────┬──────────────────────────────────────────────┤
│ CONTENTS      │ ┌ TL;DR  (AI) ─────────────────────────────┐ │
│ 1 Setup       │ │ 2-4 sentences                             │ │
│ 2 Writing API │ │ Key takeaways: • … • …                    │ │
│ 3 Testing     │ └───────────────────────────────────────────┘ │
│               │                                               │
│ (sticky,      │ ── Chapter 1 · Setup ──────────────────────── │
│  collapses    │ #1 Creating a virtual environment  ▶ 00:00–01:30│
│  on phones)   │ ┌─────────────────────────────────────────┐   │
│               │ │           [ screenshot ]                │   │
│               │ │       (click to view full size)         │   │
│               │ └─────────────────────────────────────────┘   │
│               │ [ Notes (AI) ]  [ Transcript ]   ← tabs        │
│               │ Notes: rewritten explanation, bullets, …      │
│               │ ┌ bash ──────────────────────── [copy] ┐      │
│               │ │ python -m venv .venv                 │      │
│               │ └──────────────────────────────────────┘      │
│               │ (Transcript tab: the exact words, unchanged)  │
└───────────────┴──────────────────────────────────────────────┘
```
- **Without enrichment:** no TL;DR box, no table of contents, and headings read "Segment 3 · 04:12–05:40".
- AI-written blocks get a small **AI** label and a tinted background. The transcript uses a plain style (R7.5).
- *(changed 2026-12-05)* Each segment has two tabs: **Notes** (AI rewrite, open by default) and **Transcript** (exact words). Tabs are plain buttons plus a few lines of JavaScript; when printing, both are shown. Without enrichment there are no tabs, just the transcript.
- Light and dark themes follow the system setting. Everything is in one file with inline CSS and a few lines of JavaScript for copy and zoom.
- Size estimate for 120 min: about 120 screenshots × about 120 KB ≈ 15 MB, within the 25 MB limit (N4).

## 8. CLI

```
python main.py run <url> [--density low|medium|high] [--min-show S] [--max-gap S]
                         [--out DIR] [--force] [--debug]
python main.py render <video-folder>
```
Progress is printed per stage, for example `[2/5] Scene analysis  6120/14400 frames`.

## 9. Error handling

| Situation | Behaviour |
|---|---|
| Bad, private or playlist URL | Clear message, exit code 1 |
| No captions and faster-whisper not installed | Message: `pip install faster-whisper`, exit code 1 |
| ffmpeg missing | Message with install hint, exit code 1 |
| Stage crashes partway | Partial output is not saved as done (files are written to `*.tmp`, then renamed), so a re-run redoes only that stage |
| Bad `enrichment.json` | Warnings, then renders what is valid |

## 10. Testing

- **Unit tests (pytest), pure logic only, no network:**
  - json3 parsing and cleanup
  - shot finding on synthetic slides (new slide, build, revisit, short screen, pan, whiteboard zoom, shared panel, webcam)
  - cut finding on synthetic shots (end cutoff, max gap, density cap)
  - capture picking (last settled run)
  - transcript-to-segment assignment and pause snapping
  - enrichment validation
- **End-to-end (manual):**
  - one short demo video (about 10 min) with captions
  - one video without captions (Whisper path)
  - one video of about 2 hours (resume and performance)
- **Tuning:** use `--debug` charts on 2–3 real coding videos and adjust the thresholds in 5.1–5.3.

## 11. Approval
- [x] Design approved by user (2026-12-05) → proceed to `tasks.md`
- [x] Change 2026-12-05 (§6.2 `notes` field, §6.3 rewrite rules, §7 Notes/Transcript tabs) approved by user (2026-12-05)
