import math

import numpy as np
import pytest

from satlint.bench import Trail, inject, main, recovers, run, summary
from satlint.detect import Streak

pytest.importorskip("skimage")


def test_recovery_criterion():
    t = Trail(0, 0, 200, 0, 5.0)
    assert recovers(Streak(10, 1, 190, -1, 10, "x"), t)
    assert not recovers(Streak(10, 8, 190, 8, 10, "x"), t)  # off the line
    assert not recovers(Streak(150, 0, 400, 0, 10, "x"), t)  # covers a quarter of it
    assert not recovers(Streak(0, 0, 200, 20, 10, "x"), t)  # another direction


def test_injected_trail_has_the_requested_peak():
    image = inject(np.zeros((50, 100)), Trail(0, 25, 99, 25, 3.0), std=2.0)
    assert image[25, 50] == pytest.approx(6.0)
    assert image[0, 50] == pytest.approx(0.0, abs=1e-6)


def test_bright_trails_are_recovered_and_the_run_is_reproducible():
    noise = np.random.default_rng(0).normal(0.0, 1.0, (200, 300))
    rows = run(noise, detectors=["hough"], peaks=[8.0], trials=3, seed=1)
    assert rows == run(noise, detectors=["hough"], peaks=[8.0], trials=3, seed=1)
    table = {r["detector"]: r for r in summary(rows)}
    assert table["hough"]["completeness"] == 1.0
    assert table["matched-filter"]["completeness"] == 1.0
    assert table["hough"]["ci95_low"] < 1.0
    assert math.isclose(table["hough"]["false_positives_per_trial"], 0.0)


def test_command_line(tmp_path, capsys):
    out = tmp_path / "rows.csv"
    code = main(["--size", "150,200", "--peaks", "6", "--trials", "2", "--output", str(out)])
    assert code == 0
    assert "| hough | 6 | 2 |" in capsys.readouterr().out
    assert "partial" in out.read_text().splitlines()[0]
    assert out.read_text().startswith("detector,peak_sigma,trial")
    assert main(["--peaks", "x"]) == 2


def test_too_small_images_and_empty_runs_are_refused(capsys):
    assert main(["--size", "64,64", "--trials", "1"]) == 2
    assert "too small" in capsys.readouterr().err
    assert main(["--size", "150,200", "--trials", "0"]) == 2


def test_mrt_tolerance_grows_with_the_reduction():
    from satlint.bench import MAX_OFFSET_PX, tolerance_px

    assert tolerance_px("hough", (2048, 2048)) == MAX_OFFSET_PX
    assert tolerance_px("mrt", (2048, 2048)) == 8.0


def test_one_brightness_alone_gives_the_same_rows_as_among_others():
    noise = np.random.default_rng(0).normal(0.0, 1.0, (200, 300))
    both = run(noise, detectors=["hough"], peaks=[2.0, 8.0], trials=2, seed=3)
    alone = run(noise, detectors=["hough"], peaks=[8.0], trials=2, seed=3)
    assert [r for r in both if r["peak_sigma"] == 8.0] == alone


def test_summarize_combines_runs(tmp_path, capsys):
    a, b = tmp_path / "a.csv", tmp_path / "b.csv"
    base = ["--size", "150,200", "--trials", "2"]
    assert main([*base, "--peaks", "6", "--output", str(a)]) == 0
    assert main([*base, "--peaks", "8", "--output", str(b)]) == 0
    capsys.readouterr()
    assert main(["--summarize", str(a), str(b)]) == 0
    out = capsys.readouterr().out
    assert "| hough | 6 | 2 |" in out and "| hough | 8 | 2 |" in out
    assert main(["--summarize", str(tmp_path / "missing.csv")]) == 2


def test_a_trail_already_in_the_image_found_again_with_other_ends_is_not_a_false_positive():
    from satlint.bench import _already
    from satlint.detect import Streak

    before = Streak(2808, 1, 3071, 1018, 50.0, "hough")  # a real trail, 1051 px
    shorter = Streak(2940, 483, 3071, 1007, 50.0, "hough")  # the same trail, found shorter
    other = Streak(523, 2399, 513, 2478, 20.0, "hough")
    assert _already(shorter, before)  # about 7 px off the first line
    assert not _already(other, before)


def test_a_short_artefact_found_again_with_another_direction_is_not_a_false_positive():
    from satlint.bench import _already
    from satlint.detect import Streak

    before = Streak(2088, 243, 2121, 319, 20.0, "hough")  # 83 px, at about 66 degrees
    again = Streak(2093, 244, 2130, 330, 20.0, "hough")  # the same place, another direction
    elsewhere = Streak(2093, 600, 2130, 690, 20.0, "hough")
    assert _already(again, before)
    assert not _already(elsewhere, before)


def test_false_streaks_are_written_with_their_ends(tmp_path):
    import csv

    image = np.random.default_rng(0).normal(0.0, 1.0, (200, 300))
    fps: list[dict] = []
    rows = run(image, detectors=["hough"], peaks=[6.0], trials=2, false_positives=fps)
    assert sum(r["false_positives"] for r in rows) == len(fps)
    out = tmp_path / "fp.csv"
    args = ["--size", "150,200", "--peaks", "6", "--trials", "2", "--false-positives", str(out)]
    assert main(args) == 0
    with out.open() as fh:
        header = next(csv.reader(fh))
    assert header == ["detector", "peak_sigma", "trial", "x0", "y0", "x1", "y1", "length_px", "snr"]
