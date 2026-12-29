import math

import numpy as np
import pytest

from satlint.detect import DetectorError, Streak, available, detector, hough

pytest.importorskip("skimage")


def noisy_image(shape=(400, 600), sigma=10.0, seed=1):
    rng = np.random.default_rng(seed)
    return 1000.0 + rng.normal(0.0, sigma, shape)


def add_streak(image, x0, y0, x1, y1, peak, width_sigma=1.2):
    """A straight streak with a Gaussian cross-section, like a satellite trail."""
    rows, cols = np.indices(image.shape)
    dx, dy = x1 - x0, y1 - y0
    length = math.hypot(dx, dy)
    along = ((cols - x0) * dx + (rows - y0) * dy) / length
    across = ((cols - x0) * dy - (rows - y0) * dx) / length
    inside = (along >= 0) & (along <= length)
    image += np.where(inside, peak * np.exp(-0.5 * (across / width_sigma) ** 2), 0.0)
    return image


def test_a_bright_streak_is_found_with_its_ends():
    image = add_streak(noisy_image(), 40, 60, 560, 330, peak=60.0)
    streaks = hough(image)
    assert len(streaks) == 1
    s = streaks[0]
    ends = sorted([(s.x0, s.y0), (s.x1, s.y1)])
    assert math.dist(ends[0], (40, 60)) < 8
    assert math.dist(ends[1], (560, 330)) < 8
    assert s.angle_deg == pytest.approx(math.degrees(math.atan2(270, 520)), abs=1.0)
    assert s.snr > 50
    assert s.detector == "hough"


def test_two_crossing_streaks_are_both_found():
    image = noisy_image()
    add_streak(image, 20, 380, 580, 20, peak=50.0)
    add_streak(image, 100, 10, 140, 390, peak=50.0)
    angles = sorted(s.angle_deg for s in hough(image))
    assert len(angles) == 2
    assert angles[0] == pytest.approx(math.degrees(math.atan2(380, 40)), abs=2.0)
    assert angles[1] == pytest.approx(math.degrees(math.atan2(-360, 560)) % 180, abs=2.0)


def test_pure_noise_gives_nothing():
    for seed in range(3):
        assert hough(noisy_image(seed=seed)) == []


def test_stars_are_not_streaks():
    image = noisy_image()
    rng = np.random.default_rng(5)
    rows, cols = np.indices(image.shape)
    for _ in range(80):
        y, x = rng.uniform(0, 400), rng.uniform(0, 600)
        image += 500.0 * np.exp(-0.5 * (((cols - x) ** 2 + (rows - y) ** 2) / 2.0**2))
    assert hough(image) == []


def test_nan_pixels_are_ignored():
    image = add_streak(noisy_image(), 40, 60, 560, 330, peak=60.0)
    image[:, 290:300] = np.nan
    assert len(hough(image)) >= 1


def test_registry():
    assert "hough" in available()
    assert detector("hough") is hough
    with pytest.raises(DetectorError, match="unknown detector"):
        detector("nope")


def test_streak_geometry():
    s = Streak(0, 0, 3, 4, 12.0, "x")
    assert s.length_px == 5
    assert Streak(3, 4, 0, 0, 1.0, "x").angle_deg == pytest.approx(s.angle_deg)


def test_a_streak_crossing_the_whole_image_reaches_its_edges():
    image = add_streak(noisy_image(), 0, 100, 599, 314, peak=60.0)
    (s,) = hough(image)
    xs = sorted([s.x0, s.x1])
    assert xs[0] < 2
    assert xs[1] > 597


def test_a_nebula_is_not_a_streak():
    image = noisy_image((400, 600))
    rows, cols = np.indices(image.shape)
    # A bright, wide glow over a quarter of the image, like a nebula or a galaxy.
    image += 400.0 * np.exp(-0.5 * (((cols - 450) ** 2 + (rows - 300) ** 2) / 90.0**2))
    assert hough(image) == []
    add_streak(image, 20, 20, 580, 120, peak=60.0)
    (s,) = hough(image)
    assert abs(s.angle_deg - math.degrees(math.atan2(100, 560))) < 1.0


def test_a_point_does_not_break_the_joining():
    from satlint.detect import _join_along

    point = Streak(5, 5, 5, 5, 1.0, "x")
    line = Streak(0, 0, 100, 0, 1.0, "x")
    # A point near a line may be joined into it; what matters is that nothing divides by 0.
    assert _join_along([line, point])[0].length_px == 100
    assert len(_join_along([point, line])) == 2


def add_star(image, x, y, peak, sigma=1.5):
    rows, cols = np.indices(image.shape)
    image += peak * np.exp(-0.5 * ((cols - x) ** 2 + (rows - y) ** 2) / sigma**2)
    return image


def test_bad_pixels_are_non_finite_or_saturated_and_their_neighbours():
    from satlint.detect import bad_pixels

    data = np.zeros((20, 20))
    data[5, 5] = np.nan
    data[15, 15] = 100.0
    bad = bad_pixels(data, saturation=100.0, grow_px=2)
    assert bad[5, 5] and bad[7, 7] and bad[3, 3] and not bad[5, 8]
    assert bad[15, 15] and bad[17, 13] and not bad[15, 18]
    # Without a saturation level, only the non-finite pixel (and its neighbours) is bad.
    assert not bad_pixels(data)[15, 15]


def test_streaks_along_rows_or_columns_that_touch_bad_pixels_are_dropped():
    from satlint.detect import drop_artifacts

    bad = np.zeros((200, 200), dtype=bool)
    bad[50:150, 100] = True  # a bleed column
    column = Streak(100.5, 10, 101.0, 190, 20.0, "hough")  # along it
    row = Streak(10, 100, 190, 100.5, 20.0, "hough")  # across it, along a row
    tilted = Streak(10, 40, 190, 160, 20.0, "hough")  # a trail crossing it at an angle
    far_row = Streak(10, 20, 190, 20, 20.0, "hough")  # along a row, away from it
    assert drop_artifacts([column, row, tilted, far_row], bad) == [tilted, far_row]


def test_a_saturated_star_with_a_bleed_trail_is_not_a_streak():
    from satlint.detect import find

    image = noisy_image()
    add_star(image, 300, 200, peak=3000.0, sigma=3.0)
    image[120:280, 299:302] = 5000.0  # the bleed trail along the column
    image = np.minimum(image, 5000.0)
    assert hough(image)  # seen without the saturation level...
    assert find("hough", image, saturation=5000.0) == []  # ...not with it


def test_a_trail_crossing_a_saturated_star_is_still_found():
    from satlint.detect import find

    image = add_streak(noisy_image(), 40, 60, 560, 330, peak=60.0)
    add_star(image, 300, 195, peak=8000.0, sigma=2.0)
    image = np.minimum(image, 5000.0)
    streaks = find("hough", image, saturation=5000.0)
    assert len(streaks) >= 1
    assert max(s.length_px for s in streaks) > 200


def test_stars_in_a_row_are_not_continuous_but_a_trail_is():
    from satlint.detect import _continuous, subtract_local_background

    stars = noisy_image(shape=(400, 800))
    for x in range(100, 701, 60):
        add_star(stars, x, 200, peak=400.0)
    trail = add_streak(noisy_image(shape=(400, 800)), 100, 200, 700, 200.5, peak=20.0)
    line = Streak(100, 200, 700, 200.5, 0.0, "hough")
    for image, expected in ((stars, False), (trail, True)):
        clean, std = subtract_local_background(image)
        assert _continuous(clean, std, line) is expected


def test_a_short_chain_of_stars_is_not_a_streak_but_a_short_trail_is():
    from satlint.detect import _continuous, subtract_local_background

    chain = noisy_image(shape=(400, 800))
    for x in range(300, 421, 12):  # stars every 12 px over 120 px, with gaps between them
        add_star(chain, x, 200, peak=100.0)
    trail = add_streak(noisy_image(shape=(400, 800)), 300, 200, 420, 200.3, peak=30.0)
    line = Streak(300, 200, 420, 200.3, 0.0, "hough")
    for image, expected in ((chain, False), (trail, True)):
        clean, std = subtract_local_background(image)
        assert _continuous(clean, std, line) is expected


def test_streaks_agree_when_the_shorter_lies_on_the_longer():
    from satlint.detect import _agree

    long_ = Streak(0, 0, 1000, 0, 20.0, "hough")
    assert _agree(Streak(200, 5, 600, -3, 20.0, "hough"), long_)
    assert _agree(long_, Streak(200, 5, 600, -3, 20.0, "hough"))
    assert not _agree(Streak(200, 50, 600, 50, 20.0, "hough"), long_)


def test_a_clear_trail_is_found_by_every_run():
    image = add_streak(noisy_image(), 40, 60, 560, 330, peak=60.0)
    one = hough(image, runs=1)
    three = hough(image, runs=3)
    assert three and len(three) <= len(one)
    assert max(s.length_px for s in three) > 400


def test_short_streaks_touching_a_bad_pixel_are_dropped_at_any_angle():
    from satlint.detect import drop_artifacts

    bad = np.zeros((400, 400), bool)
    bad[200, 200] = True
    short = Streak(150, 150, 250, 250, 20.0, "hough")  # 141 px, 45 degrees, through it
    long_ = Streak(0, 0, 399, 399, 20.0, "hough")  # 564 px, same line
    elsewhere = Streak(0, 300, 100, 390, 20.0, "hough")
    assert drop_artifacts([short, long_, elsewhere], bad) == [short, long_, elsewhere]
    assert drop_artifacts([short, long_, elsewhere], bad, short_px=300) == [long_, elsewhere]


def test_streaks_along_an_image_edge_are_dropped():
    from satlint.detect import drop_along_edges

    left = Streak(2, 10, 9, 260, 30.0, "hough")
    top = Streak(100, 495, 400, 490, 30.0, "hough")
    across = Streak(2, 10, 480, 300, 30.0, "hough")  # starts at the edge, leaves it
    corner = Streak(3, 3, 300, 2, 30.0, "hough")  # along the bottom edge
    assert drop_along_edges([left, top, across, corner], (500, 500)) == [across]


def test_a_wide_elongated_blob_is_not_a_streak():
    from satlint.detect import _narrow

    clean = np.zeros((300, 300))
    trail = add_streak(clean.copy(), 20, 150, 280, 150, peak=50.0)
    blob = add_streak(clean.copy(), 100, 150, 200, 150, peak=50.0, width_sigma=12.0)
    on_trail = Streak(20, 150, 280, 150, 40.0, "hough")
    blob_edge = Streak(100, 140, 200, 140, 40.0, "hough")  # along its side, as Hough does
    assert _narrow(trail, 10.0, on_trail)
    assert not _narrow(blob, 10.0, blob_edge)
    assert not _narrow(blob, 10.0, Streak(100, 150, 200, 150, 40.0, "hough"))
