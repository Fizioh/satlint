import math

import numpy as np
import pytest

from satlint.detect import detector

from .test_detect import add_streak, noisy_image

pytest.importorskip("acstools")
pytest.importorskip("photutils")


def _ends(s):
    return sorted([(s.x0, s.y0), (s.x1, s.y1)])


def test_mrt_finds_a_partial_trail_with_its_ends():
    image = add_streak(noisy_image((200, 300)), 20, 40, 200, 130, peak=40.0)
    streaks = detector("mrt")(image)
    assert streaks
    s = streaks[0]
    assert s.detector == "mrt"
    ends = _ends(s)
    assert math.dist(ends[0], (20, 40)) < 10
    assert math.dist(ends[1], (200, 130)) < 10


def test_mrt_on_a_reduced_image_returns_full_size_pixels():
    image = add_streak(noisy_image((200, 300)), 0, 20, 299, 170, peak=40.0)
    (s, *_) = detector("mrt")(image, max_side_px=150)  # reduced by 2
    ends = _ends(s)
    assert ends[0][0] < 5 and abs(ends[0][1] - 20) < 5
    assert ends[1][0] > 294 and abs(ends[1][1] - 170) < 5


def test_mrt_on_pure_noise_finds_nothing():
    assert detector("mrt")(noisy_image((200, 300), seed=7)) == []
    assert detector("mrt")(np.zeros((50, 50))) == []


def test_mrt_keeps_the_whole_of_a_vertical_trail():
    image = add_streak(noisy_image((340, 340)), 150, 30, 150, 330, peak=40.0)
    (s, *_) = detector("mrt")(image)
    ys = sorted([s.y0, s.y1])
    assert ys[0] < 40 and ys[1] > 320
    assert abs(s.x0 - 150) < 3 and abs(s.x1 - 150) < 3
