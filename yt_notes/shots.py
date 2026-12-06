import cv2
import numpy as np

GRID = (16, 9)  # cells across, cells down
DILATE = np.ones((5, 5), np.uint8)


class ShotFinder:
    """Turns 1-per-second thumbnails into shots: one per distinct settled screen (design 5.1).

    A screen that only adds to the previous one (slide build, more code, more drawing) or is a
    near-duplicate of it replaces it; a screen seen before (revisited slide) gets no new shot;
    the same canvas panned or zoomed (whiteboard) stays one shot for up to max_span seconds.
    """

    def __init__(self, min_show=10, max_span=180, cell_diff=12, still=0.02, same=0.05, build=0.95, dup=0.08):
        self.min_show = min_show    # seconds a screen must stay to count
        self.max_span = max_span    # longest stretch of one moving canvas (whiteboard) kept as one shot
        self.cell_diff = cell_diff  # mean pixel change (0-255) that marks a cell as changed
        self.still = still          # share of changed cells below which two seconds are "still"
        self.same = same            # ... below which two settled moments are the same screen
        self.build = build          # share of old content cells kept for the new screen to be a build
        self.dup = dup              # share of changed cells below which two screens are duplicates

    def find(self, thumbs, ignore=None):
        """thumbs: grayscale frames, one per second. ignore: 9x16 bool cells (webcam). Returns shot dicts."""
        if ignore is not None and ignore.any():
            mask = cv2.resize(ignore.astype(np.uint8), thumbs[0].shape[::-1], interpolation=cv2.INTER_NEAREST) > 0
            thumbs = [np.where(mask, 0, t).astype(np.uint8) for t in thumbs]
        shots = []
        for screen in self._screens(thumbs):
            self._add(shots, screen)
        return [{k: s[k] for k in ("start", "end", "capture", "novelty")} for s in shots]

    # --- helpers ---

    def _screens(self, thumbs):
        """Settled screens: stretches where the picture stays put for at least min_show seconds."""
        screens = []
        for t in range(len(thumbs) - 2):
            if self._diff(thumbs[t], thumbs[t + 1]) >= self.still or self._diff(thumbs[t + 1], thumbs[t + 2]) >= self.still:
                continue
            if screens and self._diff(screens[-1]["img"], thumbs[t]) <= self.same:
                screens[-1].update(end=t, img=thumbs[t])
            else:
                screens.append({"start": t, "end": t, "img": thumbs[t]})
        return [s for s in screens if s["end"] - s["start"] + 1 >= self.min_show]

    def _add(self, shots, s):
        prev = shots[-1] if shots else None
        if prev and (self._kept(prev["img"], s["img"]) >= self.build or self._diff(prev["img"], s["img"]) <= self.dup):
            prev.update(end=s["end"], img=s["img"], capture=s["end"])  # build-up: keep the fuller screen
        elif prev and any(self._diff(k["img"], s["img"]) <= self.dup for k in shots[:-1]):
            prev["end"] = s["end"]  # revisit: its time joins the previous shot, picture unchanged
        elif prev and s["end"] - prev["start"] <= self.max_span and self._moved_view(prev["img"], s["img"]):
            prev.update(end=s["end"], img=s["img"], capture=s["end"])  # whiteboard panned/zoomed: keep latest view
        else:
            novelty = 1.0 - self._kept(prev["img"], s["img"]) if prev else 1.0
            shots.append({**s, "capture": s["end"], "novelty": round(novelty, 3)})

    def _diff(self, a, b):
        """Share of grid cells that changed between two frames."""
        return (cv2.resize(cv2.absdiff(a, b), GRID, interpolation=cv2.INTER_AREA) > self.cell_diff).mean()

    @staticmethod
    def _kept(a, b):
        """Share of a's content cells whose lines are still in b (b aligned to a first, so pans don't count)."""
        (dx, dy), _ = cv2.phaseCorrelate(a.astype(np.float32), b.astype(np.float32))
        b = cv2.warpAffine(b, np.float32([[1, 0, -dx], [0, 1, -dy]]), (b.shape[1], b.shape[0]))
        ea = (cv2.Canny(a, 60, 160) > 0).astype(np.float32)
        kept = ea * (cv2.dilate((cv2.Canny(b, 60, 160) > 0).astype(np.uint8), DILATE) > 0)
        area = cv2.resize(ea, GRID, interpolation=cv2.INTER_AREA)
        ratio = cv2.resize(kept, GRID, interpolation=cv2.INTER_AREA) / np.maximum(area, 1e-6)
        content = area > 0.01
        return float((ratio[content] >= 0.7).mean()) if content.any() else 1.0

    @staticmethod
    def _moved_view(a, b, min_matches=30, min_spread=0.1):
        """True if b is a's canvas panned or zoomed: many features share one move, and the move is not zero.
        Fixed elements shared by different slides (logo, phone mockup, app toolbar) match without moving."""
        found = ShotFinder._feature_move(a, b)
        if found is None or len(found[1]) < min_matches:
            return False
        m, points = found
        moved = abs(m[0, 2]) >= 3 or abs(m[1, 2]) >= 3 or abs(np.hypot(m[0, 0], m[1, 0]) - 1) >= 0.05
        return moved and ShotFinder._spread(points, a) >= min_spread

    @staticmethod
    def _feature_move(a, b):
        """(shift+zoom matrix taking b onto a, a's matching points that fit it), or None."""
        orb = cv2.ORB_create(1500, fastThreshold=10)
        (ka, da), (kb, db) = orb.detectAndCompute(a, None), orb.detectAndCompute(b, None)
        if da is None or db is None:
            return None
        pairs = cv2.BFMatcher(cv2.NORM_HAMMING, crossCheck=True).match(da, db)
        if len(pairs) < 8:
            return None
        pa = np.float32([ka[p.queryIdx].pt for p in pairs])
        pb = np.float32([kb[p.trainIdx].pt for p in pairs])
        m, fits = cv2.estimateAffinePartial2D(pb, pa, method=cv2.RANSAC, ransacReprojThreshold=2)
        return None if m is None else (m, pa[fits.ravel() > 0])

    @staticmethod
    def _spread(points, a):
        """Share of a's content cells that hold at least one of the points."""
        h, w = a.shape
        cells = np.zeros(GRID[::-1], bool)
        cells[(points[:, 1] * GRID[1] / h).astype(int), (points[:, 0] * GRID[0] / w).astype(int)] = True
        content = cv2.resize((cv2.Canny(a, 60, 160) > 0).astype(np.float32), GRID, interpolation=cv2.INTER_AREA) > 0.01
        return (cells & content).sum() / max(1, content.sum())
