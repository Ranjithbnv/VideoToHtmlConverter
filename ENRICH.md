# ENRICH.md: how Claude writes the AI notes

The user runs `python main.py run <url>`, then asks Claude Code: **"enrich output/&lt;title&gt; [&lt;id&gt;]"**.
Claude follows these steps exactly. The result is `enrichment.json` in that folder; the tool turns it into the page.

## Steps

1. **Read** `segments.json` (each segment: `id`, `start`, `end`, `capture`, `image`, `text`) and `meta.json` (title, channel).
2. **If `enrichment.json` already exists**, load it and continue with the first segment that has no entry. Never redo finished ones.
3. **Work in batches of about 15 segments.** For each segment in the batch:
   - Look at the screenshot (`frames/NNN.jpg`) and read the segment's `text`.
   - Write its `heading`, `notes` and `code` (rules below).
4. **Save `enrichment.json` after every batch**, so an interrupted run loses at most one batch.
5. **After the last batch**, read back all headings and notes (not the screenshots) and add `chapters`, `tldr` and `takeaways`.
6. **Render:** `.\.venv\Scripts\python.exe main.py render "output/<title> [<id>]"`. Fix any warning it prints, then render again.
7. Tell the user the page is ready, with its path.

## File format (`enrichment.json`)

```json
{
  "version": 1,
  "tldr": "2-4 sentences: what the video teaches and the main approach.",
  "takeaways": ["A key step, rule or gotcha the presenter stresses", "..."],
  "chapters": [
    { "title": "Why guardrails", "start_segment": 1 },
    { "title": "Input guardrails", "start_segment": 4 }
  ],
  "segments": {
    "1": {
      "heading": "Why AI agents need guardrails",
      "notes": "Paragraph text.\n- bullet\n- bullet\n\nNext paragraph with **bold** and `code`.",
      "code": [ { "lang": "python", "text": "analyzer = AnalyzerEngine()" } ]
    }
  }
}
```

Every field is optional. Keys in `segments` are segment ids as strings. Chapter `start_segment` values go up in order.

## Rules for `notes` (the main text: shown first, in the Notes tab)

Rewrite what the presenter **says** in this segment, **in the presenter's own teaching voice**, as clean written prose.

- **The transcript is the source.** Explain what is said, not what the slide says. Use the screenshot only to spell names correctly (Whisper mishears them), read code, and know what the presenter is pointing at.
- **Write as the presenter.** First person ("I", "we", "you"), the way they teach: keep their explanations, reasoning, analogies, examples, the questions they put to the audience and their answers, their opinions and predictions. Answers to audience questions stay in, phrased as "Someone asked ...".
- **Keep the substance, drop the chatter.** Remove "clear everyone?", "quick plus one", "yes or no?", unmuting, greetings, repeats and false starts. Everything that teaches stays.
- **Length:** about 60–80% of the transcript's words. A segment that is mostly chatter can be much shorter.
- **Read the neighbours.** Also read the previous and next segment's `text`. Boundaries can cut a sentence or a thought: finish the thought that starts here, and don't repeat what the neighbour covers.
- **Rephrase only.** Never add facts, opinions, advice, versions or best practices that are not in the transcript or on screen.
- **Keep it exact:** technical terms, library, class and function names, numbers and commands stay as said or shown.
- **Structure:** short paragraphs. Use `- ` bullets for steps, components, options or lists. Use `**bold**` for the key term of a point, `*italic*` for quoted examples, and `` `code` `` for names from code. Nothing else: no headings, tables, links or HTML.
- If the transcript and the screen disagree, keep the presenter's words for their claim and note what the screen shows.

## Rules for `heading`

- 3–7 words, sentence case, saying what this segment does or explains, e.g. "Masking PII with Presidio".
- No numbering and no "Segment N"; the page adds the number.

## Rules for `code`

- Only text that is **clearly readable in the screenshot**: commands, code, file names, URLs, config.
- Copy it exactly, including indentation. If part is cut off or blurry, include only the readable part, or skip the block. **Never guess or complete it.**
- `lang` is the language as shown: `python`, `bash`, `powershell`, `json`, `yaml`, `text`...
- Skip it when the screen shows no code (slides, diagrams, the presenter's face).

## Rules for `chapters`, `tldr`, `takeaways`

- **Chapters:** 3–10 per video, each covering consecutive segments that share one topic; title 2–5 words. The first chapter starts at segment 1.
- **TL;DR:** 2–4 sentences: what the video teaches, the approach, the tools used.
- **Takeaways:** 3–7 bullets: the steps, rules and gotchas the presenter stresses. Same rephrase-only rule as `notes`.

## Before saving, check

- Every claim in `notes` can be traced to the transcript or the screenshot.
- Every `code` block matches the screenshot character for character.
- `enrichment.json` is valid JSON (the render step warns if not).
