import cv2
import numpy as np

from yt_notes.shots import ShotFinder

H, W = 180, 320


def slide(*boxes):
    """A white slide with dark outlined boxes: (x, y, w, h) each. Stands in for titles, text, diagrams."""
    img = np.full((H, W), 245, np.uint8)
    for x, y, w, h in boxes:
        cv2.rectangle(img, (x, y), (x + w, y + h), 30, 2)
        cv2.line(img, (x + 6, y + h // 2), (x + w - 6, y + h // 2), 30, 1)
    return img


def video(*parts):
    """Thumbnails at 1 per second: (image, seconds) parts back to back, with a 1 s blank transition between."""
    frames = []
    for img, seconds in parts:
        frames += [img] * seconds + [np.full((H, W), 128, np.uint8)]
    return frames


TITLE_A, TITLE_B = (20, 15, 200, 25), (20, 15, 120, 25)
BODY = [(20, 60, 80, 50), (120, 60, 80, 50), (220, 60, 80, 50)]
FOOTER = (20, 160, 280, 10)

finder = ShotFinder()  # min 10 s on screen


def test_new_slide_on_same_template_is_a_new_shot():
    a = slide(TITLE_A, BODY[0], FOOTER)
    b = slide(TITLE_B, BODY[1], FOOTER)              # same footer, new title and body
    assert len(finder.find(video((a, 20), (b, 20)))) == 2


def test_slide_build_keeps_only_the_finished_slide():
    step1 = slide(TITLE_A, BODY[0], FOOTER)
    step2 = slide(TITLE_A, BODY[0], BODY[1], FOOTER)
    step3 = slide(TITLE_A, *BODY, FOOTER)
    shots = finder.find(video((step1, 15), (step2, 15), (step3, 15)))
    assert len(shots) == 1
    assert shots[0]["capture"] >= 32                  # captured on the finished build


def test_revisited_slide_gets_no_new_shot():
    a = slide(TITLE_A, BODY[0], FOOTER)
    b = slide(TITLE_B, BODY[2], FOOTER)
    shots = finder.find(video((a, 20), (b, 20), (a, 20)))
    assert len(shots) == 2
    assert shots[1]["end"] > 50                       # the revisit's time joins slide b's shot
    assert shots[1]["capture"] < 42                   # but the picture stays slide b


def test_screens_shorter_than_min_show_are_ignored():
    a = slide(TITLE_A, BODY[0], FOOTER)
    flash = slide(TITLE_B, BODY[2], FOOTER)
    c = slide((60, 15, 200, 25), (40, 70, 240, 60), FOOTER)
    assert len(finder.find(video((a, 20), (flash, 5), (c, 20)))) == 2


def test_panned_drawing_counts_as_the_same_build():
    board = slide((40, 40, 80, 40), (160, 40, 80, 40), (100, 110, 80, 40))
    panned = np.roll(board, 15, axis=1)               # whiteboard moved sideways
    assert len(finder.find(video((board, 20), (panned, 20)))) == 1


def scribbles(img, seed, x0=0, y0=0, w=None, h=None):
    """Writes random short words over a region: stands in for handwriting or dense slide text."""
    rng = np.random.default_rng(seed)
    w, h = w or img.shape[1], h or img.shape[0]
    for _ in range(w * h // 900):
        word = "".join(rng.choice(list("ABEFHKMNRTXZ0123456789"), 4))
        x, y = x0 + int(rng.integers(0, w - 50)), y0 + int(rng.integers(12, h))
        cv2.putText(img, word, (x, y), cv2.FONT_HERSHEY_SIMPLEX, 0.4, 30, 1)
    return img


BOARD = scribbles(np.full((2 * H, 2 * W), 245, np.uint8), seed=1)


def view(x, y, zoom=1.0):
    """What the screen shows of BOARD: a window at (x, y), zoom < 1 shows more of the board."""
    return cv2.resize(BOARD[y:y + int(H / zoom), x:x + int(W / zoom)], (W, H), interpolation=cv2.INTER_AREA)


def test_whiteboard_panned_and_zoomed_is_one_shot():
    shots = finder.find(video((view(0, 0), 20), (view(120, 60), 20), (view(60, 30, 0.8), 20)))
    assert len(shots) == 1
    assert shots[0]["capture"] >= 42                  # in the latest view (42-61 s)


def test_moving_canvas_starts_a_new_shot_after_max_span():
    parts = [(view(x, 40), 20) for x in (0, 100, 200, 300)]
    assert len(ShotFinder(max_span=50).find(video(*parts))) == 2


def test_slides_sharing_a_fixed_panel_stay_separate():
    panel = scribbles(np.full((H, W), 245, np.uint8), seed=2, x0=200, y0=20, w=110, h=150)   # e.g. a phone mockup
    a = scribbles(panel.copy(), seed=3, w=190)
    b = scribbles(panel.copy(), seed=4, w=190)
    assert len(finder.find(video((a, 20), (b, 20)))) == 2


def test_ignored_cells_do_not_break_a_still_screen():
    a = slide(TITLE_A, *BODY, FOOTER)
    frames = []
    for t in range(30):                               # a "webcam" in the top-right corner keeps changing
        f = a.copy()
        f[:30, 280:] = (t * 37) % 255
        frames.append(f)
    ignore = np.zeros((9, 16), bool)
    ignore[:2, 14:] = True
    assert len(finder.find(frames, ignore)) == 1
    assert len(finder.find(frames)) == 0              # without the mask it never looks still
