import json
import re
import shutil
from pathlib import Path

# Files from the download stage. --force keeps these so a long video
# is not downloaded again.
DOWNLOADS = {"video.mp4", "meta.json", "captions.en.json3"}


def safe_name(text, limit=80):
    """A video title usable as a Windows file or folder name."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1f]', " ", text)
    text = " ".join(text.split())[:limit]
    return text.rstrip(" .") or "video"


def video_folder(out, meta):
    """output/<title> [<id>]. Reuses an existing folder for the same video id, even if the title changed."""
    out = Path(out)
    if out.is_dir():
        for d in out.iterdir():
            if d.is_dir() and d.name.endswith(f"[{meta['id']}]"):
                return d
    return out / f"{safe_name(meta['title'])} [{meta['id']}]"


class Workspace:
    """One folder per video: output/<video-id>/. A stage is 'done' when its file exists."""

    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, name):
        return self.root / name

    def has(self, name):
        return self.path(name).exists()

    def tmp(self, name):
        """Path to write to first; call commit() when the write is complete."""
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        return path.with_name(path.name + ".tmp")

    def commit(self, name):
        self.tmp(name).replace(self.path(name))

    def save_json(self, name, data):
        self.tmp(name).write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
        self.commit(name)

    def load_json(self, name):
        return json.loads(self.path(name).read_text(encoding="utf-8"))

    def clear(self):
        """Delete all processed results but keep the downloaded files."""
        for item in self.root.iterdir():
            if item.name in DOWNLOADS:
                continue
            if item.is_dir():
                shutil.rmtree(item)
            else:
                item.unlink()
