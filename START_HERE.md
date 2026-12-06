# Start here: picking up yt-notes

Turns a YouTube coding video into one HTML page: screenshots + exact English transcript.

## 1. Open the project

Open the project folder in VS Code, then open a terminal there (`Ctrl+``). It is PowerShell by default.

```powershell
cd "C:\Coding Space\youtube to html Converter"
```

## 2. Continue with Claude

Start Claude from **this folder**, so it finds the project's history and notes:

```powershell
claude --continue      # reopens the last conversation in this folder
claude --resume        # or pick from a list of past conversations
```

In VS Code, open the Claude Code panel and pick the conversation from its history.

Then say what you want next, for example **enrich "output\Video Title [VIDEO_ID]"**.

## 3. Run the tool

No need to activate the virtual environment. Call its Python directly:

```powershell
# Make notes for a video (about 1-2 min for a 10-min video)
.\.venv\Scripts\python.exe main.py run "https://www.youtube.com/watch?v=VIDEO_ID"

# Rebuild the HTML from saved data (no download, takes about 1 second)
.\.venv\Scripts\python.exe main.py render "output\Video Title [VIDEO_ID]"
```

The result is in `output\Video Title [VIDEO_ID]\Video Title.html`, named after the video. Double-click it to open it in your browser.

### Options for `run`

| Option | What it does |
|---|---|
| `--density low\|medium\|high` | At most 4, 7 (default) or 12 screenshots per 10 min |
| `--min-show 15` | Ignore screens shown for less than this many seconds (default 10) |
| `--max-gap 120` | Longest stretch without a screenshot, in seconds (default 180) |
| `--force` | Redo everything except the download (needed after changing `--density`) |
| `--debug` | Also save `debug\scores.png`, showing why each screenshot was picked |
| `--out DIR` | Output folder (default: `output`) |

If a run stops partway (Ctrl+C, crash), run the same command again. It continues from the last finished stage.

### Add the AI notes (optional)

After `run`, ask Claude in Claude Code:

> enrich "output\Video Title [VIDEO_ID]"

Claude follows [ENRICH.md](ENRICH.md): it reads the transcript, looks at every screenshot, and writes `enrichment.json` with a heading, rewritten notes and on-screen code for each section, plus chapters and a TL;DR. Then it re-renders the page. Each section gets two tabs: **Notes** (AI, shown first) and **Transcript** (exact words).

## 4. Where things are

| Path | What |
|---|---|
| `specs\` | Requirements, design and task list. `tasks.md` shows progress. |
| `main.py` | The command line |
| `yt_notes\` | The code: downloader, audio, video, segments, renderer |
| `tests\` | Unit tests: `.\.venv\Scripts\python.exe -m pytest -q` |
| `output\Video Title [VIDEO_ID]\` | Everything for one video (not in git) |

## 5. Progress (as of 2026-12-05)

- [x] Milestone 1: setup
- [x] Milestone 2: download and transcript (English audio, Whisper on the GPU)
- [x] Milestone 3: screenshot selection
- [x] Milestone 4: segments, HTML page, `main.py`
- [x] Milestone 5: AI layer (Notes/Transcript tabs, code blocks, chapters, TL;DR) and `ENRICH.md`
- [x] Milestone 6: testing on more videos, distinct-screen screenshots, presenter-voice notes, README

GitHub: https://github.com/Ranjithbnv/VideoToHtmlConverter (one commit per milestone).

## 6. Setting up on a new PC

Install Python 3.13, ffmpeg and Node.js first, then:

```powershell
git clone https://github.com/Ranjithbnv/VideoToHtmlConverter.git
cd VideoToHtmlConverter
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

`faster-whisper` and `nvidia-cublas-cu12` are only needed for videos without usable English captions. The second one makes that step about 7× faster on an NVIDIA GPU.

## 7. If something goes wrong

| Problem | Fix |
|---|---|
| Notes come out in another language | The tool picks the English audio track. If the video has none, it can't make English notes. |
| "GPU not available ... Using CPU" | Still works, just slower. Reinstall: `.\.venv\Scripts\python.exe -m pip install nvidia-cublas-cu12` |
| YouTube download errors | Update yt-dlp: `.\.venv\Scripts\python.exe -m pip install -U yt-dlp yt-dlp-ejs` |
| `git push` asks to sign in | Run it in the VS Code terminal; a browser window opens for GitHub. |
