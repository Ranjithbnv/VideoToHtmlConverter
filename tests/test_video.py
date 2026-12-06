import numpy as np

from yt_notes.video import VideoProcessor

FPS = 2
vp = VideoProcessor(None)  # medium: min 10 s on screen, max gap 180 s, 7 shots per 10 min


def shot(start, novelty=0.5, capture=None):
    return {"start": start, "end": start + 20, "capture": capture or start + 15, "novelty": novelty}


def test_one_cut_per_shot_after_the_first():
    scores = np.zeros(300 * FPS)
    assert vp.find_cuts(scores, [shot(0, 1.0), shot(60), shot(150)]) == [60.0, 150.0]


def test_shot_too_close_to_the_end_gets_no_cut():
    scores = np.zeros(300 * FPS)
    assert vp.find_cuts(scores, [shot(0, 1.0), shot(150), shot(295)]) == [150.0]


def test_long_stretch_without_shots_gets_filler_cuts():
    s = np.zeros(400 * FPS)
    s[[100 * FPS, 210 * FPS, 300 * FPS]] = [0.1, 0.3, 0.2]   # minor changes only
    cuts = vp.find_cuts(s, [])
    assert cuts == [100.0, 210.0, 300.0]
    bounds = [0] + cuts + [400]
    assert all(b - a <= 180 for a, b in zip(bounds, bounds[1:]))


def test_count_cap_drops_the_least_new_shots():
    scores = np.zeros(600 * FPS)
    shots = [shot(t, novelty=0.9 if t % 120 == 0 else 0.1) for t in range(0, 600, 30)]   # 20 shots in 10 min
    cuts = vp.find_cuts(scores, shots)
    assert len(cuts) + 1 <= 7
    assert {120.0, 240.0, 360.0, 480.0} <= set(cuts)            # all the new-looking ones survive


def test_density_presets_change_the_count():
    scores = np.zeros(600 * FPS)
    shots = [shot(t) for t in range(0, 600, 25)]
    counts = [len(VideoProcessor(None, density=d).find_cuts(scores, shots)) + 1 for d in ("low", "medium", "high")]
    assert counts[0] < counts[1] < counts[2]


def test_capture_comes_from_the_last_shot_in_each_segment():
    scores = np.zeros(300 * FPS)
    shots = [shot(0, capture=40), shot(60, capture=70), shot(90, capture=110)]   # shot at 90 was capped away
    assert vp.pick_captures(scores, shots, [60.0]) == [40.0, 110.0]


def test_capture_without_shot_is_middle_of_last_settled_run():
    s = np.full(60 * FPS, 0.1)          # typing the whole time...
    s[20:30] = 0.0                       # ...settled at 10-15 s
    s[80:90] = 0.0                       # ...and again at 40-45 s (the last one)
    assert vp.pick_captures(s, [], []) == [42.0]


def test_capture_without_settled_run_uses_stillest_late_frame():
    s = np.full(60 * FPS, 0.1)
    s[100] = 0.03
    s[10] = 0.0                          # stiller, but early in the segment
    assert vp.pick_capture(s, 0, 60) == 50.0


def test_static_mask_finds_always_changing_cells():
    changes = np.zeros((10, 9, 16), bool)
    changes[:, 0, 15] = True            # e.g. a webcam in the corner
    changes[2, 4, 4] = True
    mask = vp._static_mask(changes)
    assert mask[0, 15] and mask.sum() == 1


def test_scroll_detected_but_new_screen_is_not():
    rng = np.random.default_rng(0)
    page = np.kron((rng.random((45, 80)) * 255).astype(np.uint8), np.ones((4, 4), np.uint8))   # blocky "text"
    scrolled = np.roll(page, -20, axis=0)
    other = np.kron((rng.random((45, 80)) * 255).astype(np.uint8), np.ones((4, 4), np.uint8))
    assert vp._is_scroll(page, scrolled)
    assert not vp._is_scroll(page, other)
