from dataclasses import asdict

from yt_notes.models import Segment
from yt_notes.workspace import Workspace


def test_json_round_trip(tmp_path):
    ws = Workspace(tmp_path / "vid")
    seg = Segment(id=1, start=0, end=30.5, capture=28, image="frames/001.jpg", text="hello")
    ws.save_json("segments.json", [asdict(seg)])
    loaded = [Segment(**d) for d in ws.load_json("segments.json")]
    assert loaded == [seg]


def test_has_and_no_tmp_left_behind(tmp_path):
    ws = Workspace(tmp_path)
    assert not ws.has("meta.json")
    ws.save_json("meta.json", {"id": "abc"})
    assert ws.has("meta.json")
    assert not ws.path("meta.json.tmp").exists()


def test_tmp_creates_subfolder(tmp_path):
    ws = Workspace(tmp_path)
    ws.tmp("frames/001.jpg").write_bytes(b"x")
    ws.commit("frames/001.jpg")
    assert ws.has("frames/001.jpg")


def test_clear_keeps_downloads(tmp_path):
    ws = Workspace(tmp_path)
    ws.save_json("meta.json", {})
    ws.path("video.mp4").write_bytes(b"v")
    ws.save_json("segments.json", [])
    ws.tmp("frames/001.jpg").write_bytes(b"x")
    ws.clear()
    assert ws.has("meta.json") and ws.has("video.mp4")
    assert not ws.has("segments.json") and not ws.has("frames")
