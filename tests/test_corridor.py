import csv
import json

import pytest
from astropy.time import TimeDelta
from astropy.wcs import WCS

from satlint.cli import main
from satlint.corridor import (
    CorridorTable,
    CorridorTableError,
    pixel_scale_arcsec,
    read_corridor_table,
)
from satlint.predict import predict

from .conftest import make_header
from .test_predict import SAT, _exposure, _radec_at

# Synthetic widths, chosen for the tests only: they are not a measurement.
TABLE = "age_min_days,age_max_days,half_width_arcsec\n0,1,45\n1,2,90\n"
# A field longer than the csv module accepts: reading it raises csv.Error.
TOO_LONG = "9" * (csv.field_size_limit() + 1)


@pytest.fixture
def table_file(tmp_path):
    def _write(text: str = TABLE):
        path = tmp_path / "corridor.csv"
        path.write_text(text)
        return path

    return _write


def test_half_width_is_the_one_of_the_bin_that_holds_the_absolute_age():
    table = CorridorTable(((0.0, 1.0, 45.0), (1.0, 2.0, 90.0)))
    assert table.half_width_arcsec(0.0) == 45.0
    assert table.half_width_arcsec(0.99) == 45.0
    assert table.half_width_arcsec(1.0) == 90.0  # a bin holds its lower bound, not its upper
    assert table.half_width_arcsec(-1.5) == 90.0  # elements newer than the exposure


def test_no_width_outside_the_table():
    table = CorridorTable(((1.0, 2.0, 90.0),))
    assert table.half_width_arcsec(2.0) is None
    assert table.half_width_arcsec(30.0) is None
    assert table.half_width_arcsec(0.5) is None


def test_read_table(table_file):
    table = read_corridor_table(
        table_file("age_max_days,half_width_arcsec,age_min_days,n\n2,90,1,7\n1,45,0,12\n")
    )
    assert table.rows == ((0.0, 1.0, 45.0), (1.0, 2.0, 90.0))


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("age_min_days,age_max_days\n0,1\n", "no column half_width_arcsec"),
        ("age_min_days,age_max_days,half_width_arcsec\n", "no row"),
        ("age_min_days,age_max_days,half_width_arcsec\n0,1,wide\n", "line 2: not a number"),
        ("age_min_days,age_max_days,half_width_arcsec\n0,1,45\n2,1,90\n", "line 3: the age bin"),
        ("age_min_days,age_max_days,half_width_arcsec\n0,1,-45\n", "line 2: half_width_arcsec"),
        ("age_min_days,age_max_days,half_width_arcsec\n0,1,nan\n", "line 2: half_width_arcsec"),
        (
            "age_min_days,age_max_days,half_width_arcsec\n0,2,45\n1,3,90\n",
            "line 3: the age bin overlaps",
        ),
        pytest.param(
            TABLE + f"2,3,{TOO_LONG}\n",
            "line 4: field larger than field limit",
            id="row that csv cannot parse",
        ),
        pytest.param(
            f"age_min_days,age_max_days,half_width_arcsec,{TOO_LONG}\n0,1,45\n",
            "line 1: field larger than field limit",
            id="header that csv cannot parse",
        ),
    ],
)
def test_unreadable_table(table_file, text, message):
    with pytest.raises(CorridorTableError, match=message):
        read_corridor_table(table_file(text))


def test_pixel_scale():
    assert pixel_scale_arcsec(WCS(make_header(scale_arcsec=3.0))) == pytest.approx(3.0)


def _exposure_on_satellite(pass_start):
    ra, dec = _radec_at(SAT, pass_start + TimeDelta(15, format="sec"))
    return _exposure(ra, dec, pass_start)  # 3 arcsec per pixel


def test_track_has_the_corridor_of_its_element_age(pass_start):
    exposure = _exposure_on_satellite(pass_start)
    (nominal,) = predict(exposure, [SAT])
    assert 0 < nominal.elements_age_days < 1  # the pass is on the day of the element epoch
    (track,) = predict(exposure, [SAT], corridor=CorridorTable(((0.0, 1.0, 45.0),)))
    assert track.corridor_half_width_arcsec == 45.0
    assert track.corridor_half_width_px == pytest.approx(15.0)
    assert track.segments == nominal.segments  # the corridor does not move the track


def test_track_has_no_corridor_without_a_table_or_outside_it(pass_start):
    exposure = _exposure_on_satellite(pass_start)
    (track,) = predict(exposure, [SAT])
    assert track.corridor_half_width_arcsec is None
    assert track.corridor_half_width_px is None
    (track,) = predict(exposure, [SAT], corridor=CorridorTable(((1.0, 2.0, 90.0),)))
    assert track.corridor_half_width_arcsec is None
    assert track.corridor_half_width_px is None


def test_cli_json(image_on_satellite, elements_file, table_file, capsys):
    args = ["predict", str(image_on_satellite), "--elements", str(elements_file), "--json"]
    assert main([*args, "--corridor", str(table_file())]) == 0
    (track,) = json.loads(capsys.readouterr().out)["tracks"]
    assert track["corridor"] == {"half_width_arcsec": 45.0, "half_width_px": 15.0}

    assert main(args) == 0
    (track,) = json.loads(capsys.readouterr().out)["tracks"]
    assert track["corridor"] is None


def test_cli_table(image_on_satellite, elements_file, table_file, capsys):
    args = ["predict", str(image_on_satellite), "--elements", str(elements_file)]
    assert main([*args, "--corridor", str(table_file())]) == 0
    assert "corridor +/-45 arcsec (15 px)" in capsys.readouterr().out

    assert main(args) == 0
    assert "corridor" not in capsys.readouterr().out


def test_cli_unreadable_table_exits_with_2(image_on_satellite, elements_file, table_file, capsys):
    bad = table_file("age_min_days,age_max_days,half_width_arcsec\n0,1,-45\n")
    args = ["predict", str(image_on_satellite), "--elements", str(elements_file)]
    assert main([*args, "--corridor", str(bad)]) == 2
    assert "corridor.csv, line 2: half_width_arcsec" in capsys.readouterr().err

    bad = table_file(TABLE + f"2,3,{TOO_LONG}\n")
    assert main([*args, "--corridor", str(bad)]) == 2
    assert "corridor.csv, line 4: field larger than field limit" in capsys.readouterr().err
