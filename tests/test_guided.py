import math

from astropy.time import Time

from satlint.detect import hough
from satlint.guided import along_tracks
from satlint.predict import Segment, Track

from .test_detect import add_streak, noisy_image

T = Time("2026-03-01T00:00:00")


def track(x0, y0, x1, y1, norad_id=1):
    return Track(norad_id, "SAT", "test", T, 0.5, True, [Segment(x0, y0, x1, y1, T, T)])


def test_a_faint_trail_near_the_prediction_is_found_where_hough_misses_it():
    # A peak of 1.5 sigma per pixel: invisible pixel by pixel, clear over 600 pixels.
    image = add_streak(noisy_image(), 20, 100, 580, 300, peak=15.0)
    assert hough(image) == []
    predicted = track(20, 100 - 9, 580, 300 - 9)  # 9 px off, across the track
    (s,) = along_tracks(image, [predicted])
    assert s.detector == "matched-filter"
    assert s.snr > 6
    # Found on the real line, not on the predicted one.
    for x, y in ((s.x0, s.y0), (s.x1, s.y1)):
        expected_y = 100 + (x - 20) * 200 / 560
        assert abs(y - expected_y) <= 1.5


def test_nothing_is_found_on_pure_noise_or_outside_the_corridor():
    assert along_tracks(noisy_image(seed=4), [track(20, 100, 580, 300)]) == []
    image = add_streak(noisy_image(), 20, 160, 580, 360, peak=15.0)  # about 56 px away
    assert along_tracks(image, [track(20, 100, 580, 300)]) == []


def test_trail_shifted_along_the_track_is_still_found():
    image = add_streak(noisy_image(), 300, 200, 590, 300, peak=20.0)
    # Predicted on the same line, but only over its first half (crossing earlier).
    (s,) = along_tracks(image, [track(10, 100, 300, 200)])
    ends = sorted([(s.x0, s.y0), (s.x1, s.y1)])
    assert math.dist(ends[0], (300, 200)) < 10
    assert math.dist(ends[1], (590, 300)) < 10


def test_a_trail_on_part_of_the_line_is_not_stretched_across_the_image():
    image = add_streak(noisy_image(), 20, 100, 250, 182, peak=40.0)
    (s,) = along_tracks(image, [track(20, 100, 580, 300)])
    ends = sorted([(s.x0, s.y0), (s.x1, s.y1)])
    assert math.dist(ends[0], (20, 100)) < 10
    assert math.dist(ends[1], (250, 182)) < 10
