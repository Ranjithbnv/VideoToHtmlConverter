import base64
from pathlib import Path

from jinja2 import Environment, FileSystemLoader

SOURCES = {"youtube-manual": "YouTube captions", "youtube-auto": "YouTube auto-captions",
           "whisper": "Whisper speech-to-text"}


def clock(seconds):
    """65 -> '01:05'; 3725 -> '1:02:05'."""
    h, rest = divmod(int(seconds), 3600)
    return f"{h}:{rest // 60:02d}:{rest % 60:02d}" if h else f"{rest // 60:02d}:{rest % 60:02d}"


class HtmlRenderer:
    """Writes notes.html: one self-contained page with embedded screenshots."""

    def __init__(self, ws):
        self.ws = ws
        self.env = Environment(loader=FileSystemLoader(Path(__file__).parent / "templates"), autoescape=True)
        self.env.filters["clock"] = clock

    def render(self, meta, segments, source):
        cards = [{"seg": s, "img": self._embed(s.image), "link": self._yt_link(meta["id"], s.start)}
                 for s in segments]
        html = self.env.get_template("notes.html.j2").render(
            meta=meta, cards=cards, source=SOURCES.get(source, source))
        self.ws.tmp("notes.html").write_text(html, encoding="utf-8")
        self.ws.commit("notes.html")
        return self.ws.path("notes.html")

    def _embed(self, name):
        """JPEG as a data: URI, so the page needs no other files (R5.1)."""
        path = self.ws.path(name)
        if not path.exists():
            return ""
        return "data:image/jpeg;base64," + base64.b64encode(path.read_bytes()).decode()

    @staticmethod
    def _yt_link(video_id, t):
        return f"https://youtu.be/{video_id}?t={int(t)}"
