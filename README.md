# yt-notes

Turns a YouTube coding or tech-talk video (up to about 2 hours) into **one self-contained HTML page** you can read in minutes:

- a **screenshot for every distinct screen**: each new slide, file, app or whiteboard view, captured once it has settled
- the **exact English transcript** for each section, with a link to that moment on YouTube
- optional **AI notes** written by Claude in Claude Code: a heading per section, the section retold in the presenter's own voice, on-screen code, chapters, a TL;DR and key takeaways

No API key is needed. The AI step runs in your Claude Code session.

## Install

You need **Python 3.13**, **ffmpeg** and **Node.js** on your PATH. Node.js is used by yt-dlp to read YouTube.

```powershell
git clone https://github.com/Ranjithbnv/VideoToHtmlConverter.git
cd VideoToHtmlConverter
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`faster-whisper` and `nvidia-cublas-cu12` are only used for videos without usable English captions. With an NVIDIA GPU, transcription is about 7× faster; without one, it falls back to the CPU.

## Use

```powershell
# 1. Make the page (about 1-2 min for a 10-min video, about 4 min for 2 h after the download)
.\.venv\Scripts\python.exe main.py run "https://www.youtube.com/watch?v=VIDEO_ID"

# 2. Rebuild the page from saved data (about 1 s)
.\.venv\Scripts\python.exe main.py render "output\Video Title [VIDEO_ID]"
```

The page is saved as `output\Video Title [VIDEO_ID]\Video Title.html`. Open it in any browser; it works offline.

| Option | What it does |
|---|---|
| `--density low\|medium\|high` | At most 4, 7 (default) or 12 screenshots per 10 minutes |
| `--min-show 15` | Ignore screens shown for less than this many seconds (default 10) |
| `--max-gap 120` | Longest stretch without a screenshot, in seconds (default 180) |
| `--force` | Redo everything except the download (needed after changing the options) |
| `--debug` | Also save `debug\scores.png`, a timeline showing why each screenshot was picked |
| `--out DIR` | Output folder (default `output`) |

If a run stops (Ctrl+C, crash), run the same command again: it continues from the last finished stage.

## Add the AI notes

After `run`, open Claude Code in this folder and say:

> enrich "output\Video Title [VIDEO_ID]"

Claude follows [ENRICH.md](ENRICH.md):
- reads the transcript and looks at every screenshot, in batches of about 15 sections
- writes `enrichment.json`
- re-renders the page

Each section then has two tabs: **Notes** (AI, shown first) and **Transcript** (exact words).

## How it works

1. **Download** with yt-dlp, preferring the English audio track.
2. **Transcript:** YouTube's English captions, or Whisper (`small.en`) on the English audio when the video wasn't spoken in English or has no captions.
3. **Scene analysis:** the video is scanned at 2 fps and 320 px. One screenshot is kept per distinct settled screen. These cases don't get a new screenshot:
   - **Slide builds and near-duplicates** are merged, keeping the fullest version.
   - **Revisited slides** reuse the earlier screenshot.
   - **A whiteboard that is panned or zoomed** stays one screenshot for up to 3 minutes.
   - **Webcam overlays** are ignored.
4. **Sections:** screenshots are captured at full resolution, and section boundaries are moved to the nearest speech pause so no sentence is split.
5. **Render** with a Jinja2 template into one HTML file with the images embedded. It has light and dark themes, click-to-zoom images and a printable layout.

Details are in [specs/](specs/): requirements, design and tasks.

## Tests

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

## Troubleshooting

| Problem | Fix |
|---|---|
| Notes come out in another language | The tool picks the English audio track. If the video has none, it can't make English notes. |
| "GPU not available ... Using CPU" | Still works, just slower. Reinstall: `.\.venv\Scripts\python.exe -m pip install nvidia-cublas-cu12` |
| YouTube download errors | Update yt-dlp: `.\.venv\Scripts\python.exe -m pip install -U yt-dlp yt-dlp-ejs` |
| Too many or too few screenshots | Use `--density`, `--min-show` or `--max-gap` with `--force`; check `--debug` |
| `render` says the folder doesn't exist | Pass the folder that `run` printed, including the `[VIDEO_ID]` part |
