import numpy as np
import pytest
from astropy.table import Table
from astropy.time import Time

from satlint.catalog import COLUMNS, catalogue, write_catalogue
from satlint.detect import Streak
from satlint.fits import read_exposure
from satlint.match import Match
from satlint.predict import Segment, Track

T = Time("2026-03-01T00:00:00")


@pytest.fixture
def exposure(write_fits):
    path = write_fits(DATE_OBS="2026-03-01T03:00:00", EXPTIME=30.0, TELESCOP="P48")
    return read_exposure(path)


def matches():
    track = Track(70001, "TEST-70001", "satchecker", T, 0.4, True, [Segment(0, 0, 1, 1, T, T)])
    return [
        Match(track, Streak(10, 20, 400, 300, 80.0, "hough"), 3.5, 0.4),
        Match(None, Streak(5, 500, 500, 480, 40.0, "hough"), None, None),
        Match(track, None, None, None),  # not detected: not a catalogue row
    ]


def test_one_row_per_detected_streak(exposure):
    table = catalogue(exposure, matches(), "hough")
    assert list(table.colnames) == list(COLUMNS)
    assert len(table) == 2
    assert list(table["status"]) == ["matched", "unmatched"]
    assert table["norad_id"][0] == 70001
    assert table["norad_id"].mask[1]
    assert table["image"][0] == "image.fits"
    # The first end is at pixel (10, 20): its sky position comes from the image WCS.
    ra, dec = exposure.wcs.pixel_to_world_values(10, 20)
    assert table["ra0"][0] == pytest.approx(float(ra))
    assert table["dec0"][0] == pytest.approx(float(dec))
    assert table.meta["site"] == "Palomar Observatory"


def test_votable_reads_back(exposure, tmp_path):
    path = tmp_path / "streaks.vot"
    write_catalogue(catalogue(exposure, matches(), "hough"), path)
    back = Table.read(path)
    assert len(back) == 2
    assert int(back["norad_id"][0]) == 70001
    assert np.ma.is_masked(back["norad_id"][1])
    assert back["snr"][0] == pytest.approx(80.0)


def test_parquet_reads_back_without_astropy(exposure, tmp_path):
    pq = pytest.importorskip("pyarrow.parquet")
    path = tmp_path / "streaks.parquet"
    write_catalogue(catalogue(exposure, matches(), "hough"), path)
    back = pq.read_table(path).to_pydict()
    assert back["status"] == ["matched", "unmatched"]
    assert back["norad_id"] == [70001, None]
    assert back["snr"][0] == pytest.approx(80.0)


def test_empty_catalogue_and_unknown_format(exposure, tmp_path):
    table = catalogue(exposure, [], "hough")
    assert len(table) == 0
    write_catalogue(table, tmp_path / "empty.vot")
    write_catalogue(table, tmp_path / "empty.parquet")
    with pytest.raises(ValueError, match="parquet"):
        write_catalogue(table, tmp_path / "streaks.csv")
