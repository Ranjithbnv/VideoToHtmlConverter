import base64
import json
import re
from itertools import groupby
from pathlib import Path

from jinja2 import Environment, FileSystemLoader
from markupsafe import Markup, escape

from yt_notes.workspace import safe_name

SOURCES = {"youtube-manual": "YouTube captions", "youtube-auto": "YouTube auto-captions",
           "whisper": "Whisper speech-to-text"}
BOLD, ITALIC = re.compile(r"\*\*(.+?)\*\*"), re.compile(r"\*(.+?)\*")
CODE_SPAN = re.compile(r"(`[^`]+`)")


def clock(seconds):
    """65 -> '01:05'; 3725 -> '1:02:05'."""
    h, rest = divmod(int(seconds), 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60:02d}:{rest % 60:02d}"


class HtmlRenderer:
    """Writes <video title>.html: one self-contained page with embedded screenshots."""

    def __init__(self, ws):
        self.ws = ws
        self.env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True)
        self.env.filters["clock"] = clock

    def render(self, meta, segments, source):
        ai = self._load_enrichment({s.id for s in segments})
        chapter_at = {c["start_segment"]: c["title"] for c in ai.get("chapters", [])}
        cards = [self._card(meta, s, ai.get("segments", {}).get(s.id, {}), chapter_at.get(s.id)) for s in segments]
        html = self.env.get_template("notes.html.j2").render(
            meta=meta, cards=cards, ai=ai, source=SOURCES.get(source, source),
            takeaways=[self._format_inline(t) for t in ai.get("takeaways", [])])
        name = f"{safe_name(meta['title'])}.html"
        self.ws.tmp(name).write_text(html, encoding="utf-8")
        self.ws.commit(name)
        return self.ws.path(name)

    def _card(self, meta, seg, ai_seg, chapter):
        return {"seg": seg, "img": self._embed(seg.image), "link": self._yt_link(meta["id"], seg.start),
                "heading": ai_seg.get("heading"), "notes": self._format_notes(ai_seg.get("notes", "")),
                "code": ai_seg.get("code", []), "chapter": chapter}

    def _embed(self, name):
        """JPEG as a data: URI, so the page needs no other files (R5.1)."""
        path = self.ws.path(name)
        if not path.exists():
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()

    @staticmethod
    def _yt_link(video_id, t):
        return f"https://youtu.be/{video_id}?t={int(t)}"

    # --- enrichment.json (design 6.2): bad fields are skipped with a warning, never a crash ---

    def _load_enrichment(self, segment_ids):
        if not self.ws.has("enrichment.json"):
            return {}
        try:
            raw = json.loads(self.ws.path("enrichment.json").read_text(encoding="utf-8"))
        except (json.JSONDecodeError, UnicodeDecodeError) as e:
            return self._warn(f"enrichment.json is not valid JSON ({e}); rendering without it", {})
        if not isinstance(raw, dict):
            return self._warn("enrichment.json must be a JSON object; rendering without it", {})
        ai = {"tldr": self._text(raw.get("tldr"), "tldr"),
              "takeaways": [t for t in self._list(raw.get("takeaways"), "takeaways") if self._text(t, "takeaway")],
              "chapters": self._chapters(raw.get("chapters"), segment_ids),
              "segments": self._segments(raw.get("segments"), segment_ids)}
        return {k: v for k, v in ai.items() if v}

    def _segments(self, raw, segment_ids):
        out = {}
        for key, value in (raw or {}).items() if isinstance(raw, dict) else []:
            sid = int(key) if str(key).isdigit() else None
            if sid not in segment_ids or not isinstance(value, dict):
                self._warn(f"enrichment: segment '{key}' skipped (unknown id or not an object)")
                continue
            out[sid] = {"heading": self._text(value.get("heading"), f"segment {key} heading"),
                        "notes": self._text(value.get("notes"), f"segment {key} notes") or "",
                        "code": [c for c in self._list(value.get("code"), f"segment {key} code")
                                 if isinstance(c, dict) and self._text(c.get("text"), f"segment {key} code")]}
        return out

    def _chapters(self, raw, segment_ids):
        chapters = [c for c in self._list(raw, "chapters") if isinstance(c, dict)
                    and self._text(c.get("title"), "chapter title") and c.get("start_segment") in segment_ids]
        starts = [c["start_segment"] for c in chapters]
        if starts != sorted(set(starts)):
            return self._warn("enrichment: chapters are not in ascending order; ignoring chapters", [])
        return chapters

    def _text(self, value, field):
        if isinstance(value, str):
            return value.strip() or None
        if value is not None:
            self._warn(f"enrichment: '{field}' should be text; skipped")
        return None

    def _list(self, value, field):
        if value is None or isinstance(value, list):
            return value or []
        return self._warn(f"enrichment: '{field}' should be a list; skipped", [])

    @staticmethod
    def _warn(message, result=None):
        print(f"  Warning: {message}")
        return result

    # --- notes formatting: escape first, then only paragraphs, "- " bullets, **bold**, *italic*, `code` ---

    def _format_notes(self, text):
        blocks = [b for b in re.split(r"\n\s*\n", text.strip()) if b.strip()]
        return Markup("\n".join(self._format_block(b) for b in blocks))

    def _format_block(self, block):
        """Runs of "- " lines become a list; other lines become a paragraph."""
        lines = [x.strip() for x in block.splitlines() if x.strip()]
        html = []
        for is_bullet, run in groupby(lines, key=lambda x: x.startswith("- ")):
            run = list(run)
            if is_bullet:
                html.append("<ul>" + "".join(f"<li>{self._format_inline(x[2:])}</li>" for x in run) + "</ul>")
            else:
                html.append(f"<p>{self._format_inline(' '.join(run))}</p>")
        return "".join(html)

    @staticmethod
    def _format_inline(text):
        """`code` spans are kept as-is; **bold** and *italic* apply only outside them."""
        html = []
        for part in CODE_SPAN.split(str(escape(text))):
            if CODE_SPAN.fullmatch(part):
                html.append(f"<code>{part[1:-1]}</code>")
            else:
                html.append(ITALIC.sub(r"<em>\1</em>", BOLD.sub(r"<strong>\1</strong>", part)))
        return Markup("".join(html))
