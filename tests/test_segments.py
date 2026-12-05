from yt_notes.models import TranscriptLine as L
from yt_notes.segments import SegmentBuilder
from yt_notes.workspace import Workspace

sb = SegmentBuilder(None)

LINES = [L(0, 4, "First we set up."), L(4.2, 9, "Then we write"), L(9.1, 12, "the handler."),
         L(13.5, 18, "Now testing starts"), L(18.1, 25, "and it passes.")]


def test_every_line_assigned_exactly_once():
    segs = sb.build([10.0], [8.0, 20.0], LINES, pauses=[12.75], duration=25)
    joined = " ".join(s.text for s in segs)
    assert joined == " ".join(x.text for x in LINES)


def test_boundary_snaps_to_pause_so_sentence_is_not_split():
    # cut at 10 s is mid-sentence ("Then we write | the handler."); pause at 12.75 s
    segs = sb.build([10.0], [8.0, 20.0], LINES, pauses=[12.75], duration=25)
    assert segs[0].text.endswith("the handler.") and segs[1].text.startswith("Now testing")
    assert segs[1].start == 12.75


def test_screenshot_time_never_moves():
    segs = sb.build([10.0], [8.0, 20.0], LINES, pauses=[12.75], duration=25)
    assert [s.capture for s in segs] == [8.0, 20.0]


def test_falls_back_to_sentence_end_without_pause():
    segs = sb.build([10.0], [8.0, 20.0], LINES, pauses=[], duration=25)
    assert segs[1].start == 12.0   # end of "the handler."


def test_no_snap_when_nothing_is_near():
    assert sb._snap(50.0, pauses=[10.0], sentence_ends=[90.0]) == 50.0


def test_save_and_load(tmp_path):
    builder = SegmentBuilder(Workspace(tmp_path))
    segs = builder.build([10.0], [8.0, 20.0], LINES, pauses=[12.75], duration=25)
    builder.save(segs)
    assert builder.load() == segs
    assert segs[0].image == "frames/001.jpg"
