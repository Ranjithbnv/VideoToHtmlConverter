import math
import subprocess

import cv2
import numpy as np

from yt_notes.models import ToolError
from yt_notes.shots import GRID, ShotFinder

# Density presets: (min seconds on screen, max gap s, max screenshots per 10 min)
DENSITY = {"low": (20, 300, 4), "medium": (10, 180, 7), "high": (6, 90, 12)}


class VideoProcessor:
    """All frame work: change scores, shots, cuts, capture moments, screenshots, duplicates."""

    def __init__(self, ws, density="medium", min_show=None, max_gap=None, fps=2, width=320, cell_diff=12,
                 still=0.02, major=0.5, settle_frames=3, dup_cells=0.05):
        self.ws = ws
        preset_show, preset_gap, self.per_10min = DENSITY[density]
        self.min_show, self.max_gap = min_show or preset_show, max_gap or preset_gap
        self.fps, self.width = fps, width
        self.cell_diff = cell_diff          # mean pixel change (0-255) that marks a cell as changed
        self.still, self.major = still, major
        self.settle_frames = settle_frames  # still frames in a row that count as "settled"
        self.dup_cells = dup_cells          # share of changed cells below which two shots are duplicates

    # --- T6: one pass over the video: change scores + shots ---

    def analyse(self):
        """Returns (scores, shots). scores: per-frame change (0-1) at `fps`. shots: distinct screens. Cached."""
        if self.ws.has("scores.npy") and self.ws.has("shots.json"):
            return np.load(self.ws.path("scores.npy")), self.ws.load_json("shots.json")
        changes, scrolls, thumbs = self._scan_frames()
        static = self._static_mask(changes)
        counted = ~static
        scores = changes[:, counted].mean(axis=1) if counted.any() else np.zeros(len(changes))
        scores[(scores >= self.major) & scrolls] = 0.1  # a small scroll is a minor change
        shots = ShotFinder(self.min_show, self.max_gap, self.cell_diff).find(thumbs, static) if thumbs else []
        with open(self.ws.tmp("scores.npy"), "wb") as f:
            np.save(f, scores.astype(np.float32))
        self.ws.commit("scores.npy")
        self.ws.save_json("shots.json", shots)
        return scores, shots

    def _scan_frames(self):
        """Streams the video at `fps`; keeps one thumbnail per second for ShotFinder (about 200 MB per hour)."""
        w, h, total = self._probe()
        cmd = ["ffmpeg", "-v", "error", "-hwaccel", "auto", "-i", str(self.ws.path("video.mp4")),
               "-vf", f"fps={self.fps},scale={w}:{h},format=gray", "-f", "rawvideo", "-"]
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
        changes, scrolls, thumbs, prev, n = [np.zeros(GRID[::-1], bool)], [False], [], None, 0
        while len(buf := proc.stdout.read(w * h)) == w * h:
            cur = np.frombuffer(buf, np.uint8).reshape(h, w)
            if n % self.fps == 0:  # one thumbnail per second
                thumbs.append(cur)
            n += 1
            if prev is not None:
                c = self._cell_changes(prev, cur)
                changes.append(c)
                scrolls.append(c.mean() >= self.major and self._is_scroll(prev, cur))
                print(f"\r  scanning video {len(changes) / total:5.1%}", end="")
            prev = cur
        proc.wait()
        print()
        return np.array(changes), np.array(scrolls), thumbs

    def _probe(self):
        cap = cv2.VideoCapture(str(self.ws.path("video.mp4")))
        if not cap.isOpened():
            raise ToolError("OpenCV cannot open video.mp4")
        w, h = cap.get(cv2.CAP_PROP_FRAME_WIDTH), cap.get(cv2.CAP_PROP_FRAME_HEIGHT)
        seconds = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
        cap.release()
        return self.width, round(self.width * h / w / 2) * 2, max(1, seconds * self.fps)

    def _cell_changes(self, prev, cur):
        """16x9 grid of booleans: which cells changed between two frames."""
        diff = cv2.absdiff(prev, cur)
        return cv2.resize(diff, GRID, interpolation=cv2.INTER_AREA) > self.cell_diff

    @staticmethod
    def _static_mask(changes):
        """Cells that change most of the time (webcam, clock) are left out of scores."""
        return changes.mean(axis=0) > 0.5

    @staticmethod
    def _is_scroll(prev, cur):
        """True if `cur` is `prev` shifted vertically by less than half the screen."""
        (dx, dy), response = cv2.phaseCorrelate(prev.astype(np.float32), cur.astype(np.float32))
        return response > 0.2 and abs(dx) < 2 and 2 <= abs(dy) < prev.shape[0] / 2

    # --- T7: cuts and capture moments ---

    def find_cuts(self, scores, shots):
        """Segment start times (after 0): one per shot, then the max-gap and density rules (design 5.3)."""
        duration = len(scores) / self.fps
        cuts = [(float(s["start"]), s["novelty"]) for s in shots
                if self.min_show <= s["start"] <= duration - self.min_show]
        cuts = self._fill_max_gaps(cuts, scores, duration)
        return [t for t, _ in self._limit_count(cuts, duration)]

    def pick_captures(self, scores, shots, cuts):
        """One capture per segment: its last shot's settled moment, else the last settled moment found."""
        bounds = [0.0] + cuts + [len(scores) / self.fps]
        captures = []
        for a, b in zip(bounds, bounds[1:]):
            inside = [s["capture"] for s in shots if a <= s["capture"] < b]
            captures.append(float(inside[-1]) if inside else self.pick_capture(scores, a, b))
        return captures

    def _fill_max_gaps(self, cuts, scores, duration):
        """Add a cut at the strongest minor change wherever two cuts are too far apart."""
        while True:
            bounds = [0.0] + [t for t, _ in cuts] + [duration]
            gap = next(((a, b) for a, b in zip(bounds, bounds[1:]) if b - a > self.max_gap), None)
            if gap is None:
                return cuts
            lo, hi = int((gap[0] + self.min_show) * self.fps), int((gap[1] - self.min_show) * self.fps)
            i = lo + int(np.argmax(scores[lo:hi]))
            cuts = sorted(cuts + [(i / self.fps, 0.0)])  # filler cuts are dropped first if over the cap

    def _limit_count(self, cuts, duration):
        """Drop the least-new cuts until the screenshot count fits the preset."""
        allowed = max(1, math.ceil(duration / 600 * self.per_10min)) - 1  # minus the first segment
        while len(cuts) > allowed:
            cuts.remove(min(cuts, key=lambda c: c[1]))
        return cuts

    def pick_capture(self, scores, start, end):
        """Capture time for [start, end): middle of the last settled run, else the stillest late frame."""
        lo, hi = int(math.ceil(start * self.fps)), min(len(scores), int(math.ceil(end * self.fps)))
        runs = self._settled_runs(scores[lo:hi])
        if runs:
            a, b = runs[-1]
            return (lo + (a + b - 1) // 2) / self.fps
        tail = lo + int((hi - lo) * 0.7)
        return (tail + int(np.argmin(scores[tail:hi]))) / self.fps if hi > tail else start

    def _settled_runs(self, scores):
        """(first, last+1) index pairs of runs of at least settle_frames still frames."""
        runs, first = [], None
        for i, still in enumerate(list(scores < self.still) + [False]):
            if still and first is None:
                first = i
            elif not still and first is not None:
                if i - first >= self.settle_frames:
                    runs.append((first, i))
                first = None
        return runs

    # --- T8: screenshots, duplicates, debug chart ---

    def grab_frame(self, t, name):
        """Full-resolution frame at t seconds, saved as a JPEG 1280 px wide (quality about 80)."""
        cmd = ["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", str(self.ws.path("video.mp4")),
               "-frames:v", "1", "-vf", "scale=1280:-2", "-q:v", "4", "-c:v", "mjpeg",
               "-f", "image2", "-update", "1", str(self.ws.tmp(name))]
        subprocess.run(cmd, check=True)
        self.ws.commit(name)

    def is_duplicate(self, name_a, name_b):
        """True if two saved screenshots are nearly the same."""
        a, b = (cv2.imread(str(self.ws.path(n)), cv2.IMREAD_GRAYSCALE) for n in (name_a, name_b))
        small = [cv2.resize(x, (self.width, self.width * x.shape[0] // x.shape[1])) for x in (a, b)]
        return self._cell_changes(*small).mean() < self.dup_cells

    def save_debug_chart(self, scores, cuts, captures, name="debug/scores.png"):
        """Score timeline: grey = scores, red = cuts, green = captures, dashed = thresholds."""
        w, h, pad = 1600, 320, 20
        img = np.full((h, w, 3), 255, np.uint8)
        x = lambda t: int(pad + t * self.fps / max(1, len(scores)) * (w - 2 * pad))
        y = lambda s: int(h - pad - min(s, 1.0) * (h - 2 * pad))
        for level, color in [(self.still, (200, 200, 0)), (self.major, (0, 140, 255))]:
            for x0 in range(pad, w - pad, 12):
                cv2.line(img, (x0, y(level)), (x0 + 6, y(level)), color, 1)
        pts = np.array([[x(i / self.fps), y(s)] for i, s in enumerate(scores)], np.int32)
        cv2.polylines(img, [pts], False, (190, 190, 190), 1)
        for times, color in [(cuts, (0, 0, 220)), (captures, (0, 170, 0))]:
            for t in times:
                cv2.line(img, (x(t), pad), (x(t), h - pad), color, 2)
        cv2.putText(img, "grey: change score   red: cut   green: screenshot   dashed: still / major",
                    (pad, 14), cv2.FONT_HERSHEY_SIMPLEX, 0.4, (0, 0, 0), 1)
        minutes = len(scores) / self.fps / 60
        step = next((s for s in (1, 2, 5, 10, 15, 30) if (w - 2 * pad) / max(minutes, 1) * s >= 45), 60)
        for m in range(0, int(minutes) + 1, step):  # labels at least 45 px apart
            cv2.putText(img, f"{m}m", (x(m * 60), h - 4), cv2.FONT_HERSHEY_SIMPLEX, 0.35, (0, 0, 0), 1)
        self.ws.tmp(name).write_bytes(cv2.imencode(".png", img)[1].tobytes())
        self.ws.commit(name)
