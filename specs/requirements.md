# yt-notes — Requirements Spec

**Status:** Approved (2026-12-05)
**Phase:** 1 of 3 (Requirements → Design → Development)
**Last updated:** 2026-12-05

---

## 1. Purpose

Turn a YouTube coding or software-demo video into one HTML page you can read quickly. It shows a few key screenshots, each paired with:

- the presenter's **exact words** while that screen was showing, and
- an **AI layer** added by Claude: a heading, a short summary, and any code or commands visible on screen.

The page also has a TL;DR, key takeaways, and a clickable table of contents organised by chapter.

## 2. Users and usage

- **User:** one person, working locally on Windows 11.
- **Typical input:** a public, English, coding or software-demo video, **up to 120 minutes** long.
- **Workflow (hybrid):**
  1. The user runs the tool with a URL. The tool works without any AI and produces a transcript-only HTML page plus a data file.
  2. Claude, in a Claude Code session, reads the screenshots and transcript and writes an enrichment file. No API key and no extra cost.
  3. The tool re-renders the HTML page with the AI layer included.

## 3. Glossary

| Term | Meaning |
|---|---|
| **Segment** | One screenshot plus the time range it covers (from its timestamp to the next screenshot's timestamp) |
| **Base notes** | The HTML page produced by the tool alone: screenshots and exact transcript |
| **Enrichment** | The AI-written data Claude adds: headings, summaries, code on screen, chapters, TL;DR, takeaways |
| **Enriched notes** | The final HTML page: base notes plus enrichment |

## 4. Functional requirements

Acceptance criteria use the "WHEN … THE TOOL SHALL …" format so each one can be tested.

### R1 — Input
- R1.1 WHEN the user runs `yt-notes <youtube-url>`, THE TOOL SHALL process that video.
- R1.2 WHEN the URL is invalid, private, members-only, or a playlist, THE TOOL SHALL stop with a clear error message.
- R1.3 WHEN the video is longer than 120 minutes, THE TOOL SHALL warn the user and continue. 120 minutes is the target length, not a hard limit.

### R2 — Transcript
- R2.1 THE TOOL SHALL use the transcript sources in this order: manual English captions, then YouTube auto-generated captions, then local speech-to-text (Whisper).
- R2.2 THE TOOL SHALL keep the transcript **word-for-word**. It may only remove the duplicated lines that auto-captions produce and join caption fragments together.
- R2.3 THE TOOL SHALL record which transcript source it used and show it in the output.
- R2.4 *(added 2026-12-05)* The notes SHALL be in English only. WHEN a video has several audio tracks, THE TOOL SHALL download the English one (for example, YouTube's English dub of a Tamil video).
- R2.5 *(added 2026-12-05)* WHEN the video was originally spoken in another language, YouTube's "English" captions are a machine translation and are not word-for-word. THE TOOL SHALL skip them and use Whisper on the English audio.

### R3 — Screenshot selection (coding and demo videos)
- R3.1 THE TOOL SHALL create a new segment for each **distinct settled screen**, such as a new slide (even on the same template), a new file or tab, a different application, or a terminal or browser opening. A screen that only adds to the previous one (slide build, more code, more drawing) or nearly repeats it replaces it; a screen shown earlier (revisited slide) gets no new segment; the same canvas panned or zoomed (whiteboard) stays one segment for up to the max gap.
- R3.2 THE TOOL SHALL ignore **minor changes**: typing, cursor movement, small scrolls, hover highlights, and the presenter's webcam overlay.
- R3.3 THE TOOL SHALL capture a **settled** frame, meaning one where the screen has stopped changing. It shall never capture mid-transition or mid-scroll. Within a segment it SHALL capture the **last** settled frame before the next major change, so typed code appears complete.
- R3.4 THE TOOL SHALL default to **at most 7 screenshots per 10 minutes**, adjustable with `--density low|medium|high` (at most 4 / 7 / 12). Over the limit, the screens that add least are dropped first.
- R3.5 THE TOOL SHALL ignore screens shown for less than a **minimum time** (10 seconds by default), and keep at most 180 seconds between screenshots by default, both configurable. If no new screen appears within the maximum, it captures a frame anyway.
- R3.6 THE TOOL SHALL drop a screenshot that is a near-duplicate of the previous one.

### R4 — Segment ↔ transcript mapping
- R4.1 Every transcript line SHALL be assigned to exactly one segment, based on its start time.
- R4.2 A segment boundary SHALL NOT split a sentence. If possible, it moves to the nearest pause in speech within ±3 seconds.

### R5 — Base notes (no AI)
- R5.1 THE TOOL SHALL produce a single self-contained HTML file with screenshots embedded, and no external files or internet needed to view it.
- R5.2 Each segment SHALL show: the screenshot, a time range linking to that moment on YouTube (`&t=NNs`), and the exact transcript.
- R5.3 The page header SHALL show the video title, channel, length, URL, transcript source, and generation date.

### R6 — Enrichment handoff (hybrid)
- R6.1 THE TOOL SHALL write `segments.json` with every segment's id, time range, screenshot path, and transcript, so Claude can read it.
- R6.2 THE TOOL SHALL accept an `enrichment.json` file that follows a documented schema and SHALL validate it before rendering. Invalid or missing fields produce warnings, never a crash.
- R6.3 Running `yt-notes render <video-folder>` SHALL rebuild the HTML page from the saved data **without re-downloading or re-processing** the video.
- R6.4 WHEN no `enrichment.json` exists, THE TOOL SHALL render base notes only.

### R7 — AI layer (written by Claude, rendered by the tool)
- R7.1 *(changed 2026-12-05)* **Heading and rewritten notes per segment:** a short title, plus the segment's content rewritten in clear technical English, the way a technical writer would explain it. Claude uses both the transcript and the screenshot. The notes may use paragraphs, bullet lists, **bold** and `inline code`, and are usually shorter than the transcript.
- R7.2 **Code and commands on screen:** the commands, code snippets, file names, and URLs visible in the screenshot, shown as copyable code blocks. Claude transcribes only what is actually visible and does not invent anything.
- R7.3 **Chapters and table of contents:** consecutive segments grouped into named chapters, with a clickable table of contents at the top.
- R7.4 **TL;DR and key takeaways** at the top of the page: what the video teaches, the main steps, and any gotchas or warnings the presenter mentions.
- R7.5 AI-written content SHALL be visually marked as AI-generated and kept separate from the exact transcript. The transcript is always the source of truth.
  *(added 2026-12-05)* Each segment SHALL show two tabs: **Notes** (the AI rewrite, open by default) and **Transcript** (the exact words). Without enrichment, the transcript is shown on its own.
- R7.6 For long videos (more than about 60 segments), enrichment SHALL work in batches so that one Claude pass doesn't need every screenshot at once.
- R7.7 *(added 2026-12-05, changed 2026-12-05)* **Rewrite rules:** the notes rewrite what the presenter says, in the presenter's own teaching voice (first person, keeping their explanations, examples and reasoning), at about 60–80% of the transcript's length, using the neighbouring segments for context. The transcript is the source; the screenshot is used for spelling, code and context. The notes SHALL NOT add facts, opinions or advice that are not in the transcript or visible on screen. Technical terms, names, numbers and commands stay exact. Classroom chatter and filler ("clear everyone?", greetings, calls to like and subscribe) are dropped.

### R8 — Long video support (≤ 120 min)
- R8.1 Every pipeline stage SHALL cache its output. Re-running the tool **resumes** from the last completed stage instead of starting over.
- R8.2 THE TOOL SHALL show progress for each stage (download %, frames analysed, segments created).
- R8.3 Scene analysis SHALL run on a low-resolution, low-frame-rate copy of the video for speed. Final screenshots come from the full-resolution video.

## 5. Non-functional requirements

| ID | Requirement |
|---|---|
| N1 | Runs on Windows 11 with Python 3.13 and ffmpeg, both already installed. Python dependencies installable with `pip`. |
| N2 | Free to use: no paid APIs and no API keys. |
| N3 | Performance, for a 120-minute video with captions on a typical laptop: about 10 minutes or less excluding download time. Whisper fallback may take 30+ minutes and SHALL show progress. |
| N4 | Output size for a 120-minute video: HTML file ≤ 25 MB (screenshots saved as JPEG, about 1280 px wide). |
| N5 | Works offline after download, except the Whisper model, which downloads once. |
| N6 | Each run stores everything in its own folder `output/<title> [<id>]/`, so a finished run is self-contained and can be re-rendered later. |
| N7 | Downloaded files are untrusted data. The tool only reads them and never executes them. |
| N8 | Code style: small, simple classes with short methods. Video work lives in one class and audio/transcript work in another. Keep the total amount of code small and easy to read. |

## 6. Out of scope (v1)

- Private, members-only, or age-restricted videos, and playlists
- Languages other than English
- Translation
- Editing notes inside the HTML page
- PDF, Word, or Markdown export (could be added in a later version)
- Claude API integration inside the tool (the hybrid workflow covers this)

## 7. Open questions

None at the moment. Add any here during review.

## 8. Approval

- [x] Requirements approved by user (2026-12-05) → proceed to `design.md`
- [x] Change 2026-12-05 (R7.1, R7.5, R7.7: rewritten notes in a Notes tab, exact transcript in a Transcript tab) approved by user (2026-12-05)
