import numpy as np

from yt_notes.video import VideoProcessor

FPS = 2


def timeline(seconds, **marks):
    """Scores at 2 fps, all still (0.0) except `t<sec>=score` marks, e.g. t65=0.9."""
    s = np.zeros(seconds * FPS)
    for key, value in marks.items():
        s[int(float(key[1:]) * FPS)] = value
    return s


vp = VideoProcessor(None)  # medium: min gap 30 s, max gap 180 s, 10 shots per 10 min


def test_major_changes_within_2s_merge_into_one_cut():
    s = timeline(300, t60=0.6, t61=0.9, t62=0.7, t200=0.8)
    assert vp._major_changes(s) == [(60.0, 0.9), (200.0, 0.8)]


def test_min_gap_keeps_the_stronger_cut():
    s = timeline(300, t60=0.6, t75=0.9, t150=0.7)
    assert vp.find_cuts(s) == [75.0, 150.0]


def test_cut_close_to_start_or_end_is_dropped():
    s = timeline(300, t10=0.9, t150=0.7, t290=0.9)
    assert vp.find_cuts(s) == [150.0]


def test_long_stretch_gets_a_cut_at_the_strongest_minor_change():
    s = timeline(400, t100=0.1, t210=0.3, t300=0.2)   # no major change at all
    cuts = vp.find_cuts(s)
    assert cuts == [100.0, 210.0, 300.0]   # 210 first, then each half is still too long
    bounds = [0] + cuts + [400]
    assert all(b - a <= 180 for a, b in zip(bounds, bounds[1:]))


def test_screenshot_count_is_capped_by_density():
    s = np.zeros(600 * FPS)
    s[[t * FPS for t in range(31, 600, 31)]] = 0.9     # 19 major changes in 10 min
    s[62 * FPS] = 1.0                                   # one clearly strongest
    cuts = vp.find_cuts(s)
    assert len(cuts) + 1 <= 10 and 62.0 in cuts


def test_density_presets_change_the_count():
    s = np.zeros(600 * FPS)
    s[[t * FPS for t in range(16, 600, 16)]] = 0.9
    counts = [len(VideoProcessor(None, density=d).find_cuts(s)) + 1 for d in ("low", "medium", "high")]
    assert counts[0] < counts[1] < counts[2]


def test_capture_is_middle_of_last_settled_run():
    s = np.full(60 * FPS, 0.1)          # typing the whole time...
    s[20:30] = 0.0                       # ...settled at 10-15 s
    s[80:90] = 0.0                       # ...and again at 40-45 s (the last one)
    assert vp.pick_capture(s, 0, 60) == 42.0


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
    page = (rng.random((180, 320)) * 255).astype(np.uint8)
    page = np.kron(page[:45, :80], np.ones((4, 4), np.uint8))   # blocky "text"
    scrolled = np.roll(page, -20, axis=0)
    other = np.kron((rng.random((45, 80)) * 255).astype(np.uint8), np.ones((4, 4), np.uint8))
    assert vp._is_scroll(page, scrolled)
    assert not vp._is_scroll(page, other)
