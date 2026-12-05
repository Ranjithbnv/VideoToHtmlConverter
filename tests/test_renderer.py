import json

from yt_notes.models import Segment
from yt_notes.renderer import HtmlRenderer, clock
from yt_notes.workspace import Workspace

META = {"id": "abc", "title": "Demo: Video", "channel": "Ch", "duration": 125,
        "url": "https://youtu.be/abc", "generated": "2026-12-05"}
SEGS = [Segment(1, 0, 60, 50, "frames/001.jpg", "so um first we install it"),
        Segment(2, 60, 125, 120, "frames/002.jpg", "then we run it")]


def render(tmp_path, enrichment=None, raw=None):
    ws = Workspace(tmp_path)
    if enrichment is not None:
        ws.path("enrichment.json").write_text(json.dumps(enrichment), encoding="utf-8")
    if raw is not None:
        ws.path("enrichment.json").write_text(raw, encoding="utf-8")
    return HtmlRenderer(ws).render(META, SEGS, "whisper").read_text(encoding="utf-8")


def test_clock():
    assert clock(65) == "01:05" and clock(3725) == "1:02:05"


def test_base_notes_without_enrichment(tmp_path):
    html = render(tmp_path)
    assert (tmp_path / "Demo Video.html").exists()
    assert "Segment 1" in html and "so um first we install it" in html
    assert 'role="tablist"' not in html and "TL;DR" not in html
    assert "https://youtu.be/abc?t=60" in html


def test_full_enrichment_adds_tabs_toc_and_code(tmp_path):
    html = render(tmp_path, {
        "tldr": "Install and run.", "takeaways": ["Use `pip`"],
        "chapters": [{"title": "Setup", "start_segment": 1}, {"title": "Run", "start_segment": 2}],
        "segments": {"1": {"heading": "Installing", "notes": "Install with **pip**:\n- step one\n- step two",
                           "code": [{"lang": "bash", "text": "pip install x"}]}}})
    assert "Installing" in html and 'role="tablist"' in html
    assert "<strong>pip</strong>" in html and "<li>step one</li>" in html
    assert "pip install x" in html and 'href="#ch2"' in html
    assert "<code>pip</code>" in html                       # inline code in takeaways
    assert "so um first we install it" in html              # exact transcript is still there
    assert "Segment 2" in html                               # segment without notes keeps its plain title


def test_notes_cannot_inject_html(tmp_path):
    html = render(tmp_path, {"segments": {"1": {"notes": "<script>alert(1)</script> **ok**"}}})
    assert "<script>alert(1)" not in html and "&lt;script&gt;" in html


def test_bad_fields_are_skipped_with_warnings(tmp_path, capsys):
    html = render(tmp_path, {"tldr": 42, "takeaways": "not a list",
                             "chapters": [{"title": "B", "start_segment": 2}, {"title": "A", "start_segment": 1}],
                             "segments": {"9": {"heading": "nope"}, "2": {"heading": "Running it"}}})
    out = capsys.readouterr().out
    assert "tldr" in out and "takeaways" in out and "ascending" in out and "'9'" in out
    assert "Running it" in html and 'class="toc"' not in html


def test_invalid_json_renders_base_notes(tmp_path, capsys):
    html = render(tmp_path, raw="{not json")
    assert "not valid JSON" in capsys.readouterr().out
    assert "Segment 1" in html


def test_inline_italic_and_code_spans_are_protected():
    html = HtmlRenderer._format_inline('**bold** and *italic*, but `"masking_char": "*" and *x*` stays code')
    assert "<strong>bold</strong>" in html and "<em>italic</em>" in html
    assert "<code>&#34;masking_char&#34;: &#34;*&#34; and *x*</code>" in html
