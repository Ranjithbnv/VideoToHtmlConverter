from dataclasses import asdict

from yt_notes.models import Segment

SENTENCE_END = (".", "?", "!")


class SegmentBuilder:
    """Joins screenshot cuts with the transcript into Segments."""

    def __init__(self, ws, snap_s=3.0):
        self.ws = ws
        self.snap_s = snap_s  # how far (seconds) a text boundary may move to avoid splitting a sentence

    def build(self, cuts, captures, lines, pauses, duration):
        """One segment per capture. Text boundaries snap to pauses; screenshots never move."""
        ends = [x.end for x in lines if x.text.endswith(SENTENCE_END)]
        bounds = [0.0] + [self._snap(c, pauses, ends) for c in cuts] + [duration]
        segments = [Segment(i, round(a, 2), round(b, 2), round(cap, 2), f"frames/{i:03d}.jpg")
                    for i, (a, b, cap) in enumerate(zip(bounds, bounds[1:], captures), 1)]
        self._assign(lines, segments)
        return segments

    def save(self, segments):
        self.ws.save_json("segments.json", [asdict(s) for s in segments])

    def load(self):
        return [Segment(**d) for d in self.ws.load_json("segments.json")]

    # --- helpers ---

    def _snap(self, cut, pauses, sentence_ends):
        """Nearest pause within snap_s, else nearest sentence end, else the cut itself (R4.2)."""
        for candidates in (pauses, sentence_ends):
            near = [p for p in candidates if abs(p - cut) <= self.snap_s]
            if near:
                return min(near, key=lambda p: abs(p - cut))
        return cut

    @staticmethod
    def _assign(lines, segments):
        """Each line goes to the segment where it starts (R4.1)."""
        for line in lines:
            seg = next((s for s in reversed(segments) if line.start >= s.start), segments[0])
            seg.text = f"{seg.text} {line.text}".strip()
