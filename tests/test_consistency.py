import pytest

from satlint.consistency import Difference, compare, main, summarise
from satlint.elements import to_tle

from .orbits import synthetic_elements


def test_timing_error_shows_up_in_track():
    older = synthetic_elements(70001, epoch="2026-03-01T00:00:00")
    advanced = (15.06 * 360.0) % 360.0
    late = synthetic_elements(70001, epoch="2026-03-02T00:00:00", mean_anomaly_deg=advanced + 1.0)
    on_time = synthetic_elements(70001, epoch="2026-03-02T00:00:00", mean_anomaly_deg=advanced)
    (d_late,) = compare([older], [late])
    (d_ok,) = compare([older], [on_time])
    # One degree of mean anomaly is about 120 km along a 550 km orbit.
    assert abs(d_late.in_track_km - d_ok.in_track_km) == pytest.approx(120, rel=0.1)
    assert abs(d_late.cross_track_km - d_ok.cross_track_km) < 1.0


def test_only_common_objects_with_a_later_epoch_are_compared():
    a = synthetic_elements(70001, epoch="2026-03-01T00:00:00")
    b = synthetic_elements(70002, epoch="2026-03-01T00:00:00")
    a_older_than_old = synthetic_elements(70001, epoch="2026-02-28T00:00:00")
    assert compare([a, b], [a_older_than_old]) == []
    assert compare([a], [synthetic_elements(70003, epoch="2026-03-02T00:00:00")]) == []


def test_summary_bins_and_outliers():
    diffs = [
        Difference(1, 0.8, 0.1, 2.0, 0.2),
        Difference(2, 0.9, 0.1, 4.0, 0.4),
        Difference(3, 0.7, 0.1, 5000.0, 0.1),  # outlier
        Difference(4, 3.0, 0.5, 10.0, 1.0),
    ]
    rows = {r["age_days"]: r for r in summarise(diffs)}
    assert rows["0.5-1"]["objects"] == 2
    assert rows["0.5-1"]["outliers"] == 1
    assert rows["0.5-1"]["in_track_km_median"] == pytest.approx(3.0)
    assert rows["2-4"]["objects"] == 1
    assert rows["0-0.5"]["objects"] == 0
    assert rows["0-0.5"]["in_track_km_median"] is None


def test_command_line(tmp_path, capsys):
    older = tmp_path / "old.tle"
    newer = tmp_path / "new.tle"
    older.write_text(to_tle([synthetic_elements(70001, epoch="2026-03-01T00:00:00")]))
    newer.write_text(
        to_tle([synthetic_elements(70001, epoch="2026-03-02T00:00:00", mean_anomaly_deg=21.6)])
    )
    rows = tmp_path / "rows.csv"
    assert main([str(older), str(newer), "--output", str(rows)]) == 0
    out = capsys.readouterr().out
    assert "1 objects compared" in out
    assert "| Age (days) |" in out
    assert rows.read_text().splitlines()[0].startswith("norad_id,age_days")
    assert main([str(tmp_path / "missing.tle"), str(newer)]) == 2
