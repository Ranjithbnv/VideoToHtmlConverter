import json
import shutil
from pathlib import Path

# Files from the download stage. --force keeps these so a long video
# is not downloaded again.
DOWNLOADS = {"video.mp4", "meta.json", "captions.en.json3"}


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
