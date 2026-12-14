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
