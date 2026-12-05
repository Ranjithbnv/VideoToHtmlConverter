import json

from yt_notes.audio import AudioProcessor
from yt_notes.models import TranscriptLine
from yt_notes.workspace import Workspace


def event(start_ms, dur_ms, *words, append=False):
    """A json3 caption event; words are (text, offset_ms) pairs."""
    e = {"tStartMs": start_ms, "dDurationMs": dur_ms, "segs": [{"utf8": t, "tOffsetMs": o} for t, o in words]}
    if append:
        e["aAppend"] = 1
    return e


SAMPLE = {"events": [
    {"tStartMs": 0, "dDurationMs": 99000, "id": 1},                         # window event, no text
    event(0, 4000, ("Hello ", 0), ("world", 500)),
    event(2000, 1000, ("\n", 0), append=True),                                # newline-only event
    event(2010, 4000, (".  ", 0), ("This ", 1200), ("is", 1500)),           # stray leading period
    event(4000, 300, ("code", 0)),                                           # short fragment, no pause
    event(8000, 2000, ("Next ", 0), ("part", 400)),                         # after a pause
]}


def make_ws(tmp_path):
    ws = Workspace(tmp_path)
    ws.path("captions.en.json3").write_text(json.dumps(SAMPLE), encoding="utf-8")
    return ws


def test_parse_uses_word_timings_and_skips_empty(tmp_path):
    lines = AudioProcessor(make_ws(tmp_path))._parse_json3(tmp_path / "captions.en.json3")
    assert [x.text for x in lines] == ["Hello world", ". This is", "code", "Next part"]
    assert lines[0].end == 0.9    # last word at 0.5 s + 0.4 s
    assert lines[1].end == 3.91   # 2.01 + 1.5 + 0.4


def test_clean_moves_punctuation_and_joins_fragments(tmp_path):
    ap = AudioProcessor(make_ws(tmp_path))
    lines = ap._clean(ap._parse_json3(tmp_path / "captions.en.json3"))
    assert [x.text for x in lines] == ["Hello world.", "This is code", "Next part"]


def test_clean_drops_exact_repeats():
    lines = [TranscriptLine(0, 2, "same line"), TranscriptLine(2, 4, "same line")]
    out = AudioProcessor(None)._clean(lines)
    assert len(out) == 1 and out[0].end == 4


def test_words_are_never_lost(tmp_path):
    ap = AudioProcessor(make_ws(tmp_path))
    lines = ap._clean(ap._parse_json3(tmp_path / "captions.en.json3"))
    assert " ".join(x.text for x in lines).replace(".", "").split() == \
        ["Hello", "world", "This", "is", "code", "Next", "part"]


def test_find_pauses():
    lines = [TranscriptLine(0, 1, "a"), TranscriptLine(1.2, 2, "b"), TranscriptLine(3, 4, "c")]
    assert AudioProcessor(None).find_pauses(lines) == [2.5]   # only the 1 s gap counts


def test_get_transcript_caches(tmp_path):
    ws = make_ws(tmp_path)
    lines, source = AudioProcessor(ws).get_transcript("auto")
    assert source == "youtube-auto" and ws.has("transcript.json")
    ws.path("captions.en.json3").unlink()          # cache must be used now
    again, source2 = AudioProcessor(ws).get_transcript()
    assert again == lines and source2 == "youtube-auto"
