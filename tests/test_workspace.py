from dataclasses import asdict

from yt_notes.models import Segment
from yt_notes.workspace import Workspace, safe_name, video_folder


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


def test_safe_name_removes_characters_windows_rejects():
    assert safe_name('C++: "Pointers" / Refs?  <Part 1>.') == "C++ Pointers Refs Part 1"
    assert safe_name("a" * 200) == "a" * 80
    assert safe_name("???") == "video"


def test_video_folder_uses_title_and_id(tmp_path):
    meta = {"id": "abc123", "title": "My: Video"}
    assert video_folder(tmp_path, meta).name == "My Video [abc123]"


def test_video_folder_reuses_existing_folder_after_title_change(tmp_path):
    (tmp_path / "Old Title [abc123]").mkdir()
    meta = {"id": "abc123", "title": "New Title"}
    assert video_folder(tmp_path, meta).name == "Old Title [abc123]"
