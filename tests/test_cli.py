import json

import pytest
from astropy.time import TimeDelta

from satlint import __version__
from satlint.cli import main
from satlint.elements import to_tle

from .orbits import synthetic_elements
from .test_predict import SAT, _first_high_pass, _radec_at


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"satlint {__version__}"


def test_no_command_prints_help(capsys):
    assert main([]) == 0
    assert "usage: satlint" in capsys.readouterr().out


@pytest.fixture(scope="module")
def pass_start():
    return _first_high_pass(SAT)


@pytest.fixture
def image_on_satellite(write_fits, pass_start):
    """A 30 s ZTF-like exposure centred where the synthetic satellite is at mid-exposure."""
    ra, dec = _radec_at(SAT, pass_start + TimeDelta(15, format="sec"))
    return write_fits(
        shape=(1000, 1000),
        wcs_kwargs={"ra": ra, "dec": dec, "scale_arcsec": 3.0},
        DATE_OBS=pass_start.isot,
        EXPTIME=30.0,
        TELESCOP="P48",
    )


@pytest.fixture
def elements_file(tmp_path):
    path = tmp_path / "elements.tle"
    path.write_text(to_tle([SAT, synthetic_elements(70002, raan_deg=280.0)]))
    return path


def test_predict_json_with_an_element_file(image_on_satellite, elements_file, capsys):
    code = main(["predict", str(image_on_satellite), "--elements", str(elements_file), "--json"])
    assert code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["objects_checked"] == 2
    assert report["site"]["name"] == "Palomar Observatory"
    (track,) = report["tracks"]
    assert track["norad_id"] == 70001
    assert track["elements"]["source"] == "file:elements.tle"
    assert track["length_px"] > 900
    assert track["segments"][0]["t0"] >= report["exposure"]["start"]


def test_predict_table(image_on_satellite, elements_file, capsys):
    assert main(["predict", str(image_on_satellite), "--elements", str(elements_file)]) == 0
    out = capsys.readouterr().out
    assert "2 objects checked, 1 expected to cross" in out
    assert "70001" in out


def test_predict_downloads_elements_when_no_file_is_given(image_on_satellite, monkeypatch, capsys):
    calls = []

    def fake_elements_for(t, **kwargs):
        calls.append(t)
        return [SAT]

    monkeypatch.setattr("satlint.sources.elements_for", fake_elements_for)
    assert main(["predict", str(image_on_satellite), "--json"]) == 0
    assert len(calls) == 1
    assert len(json.loads(capsys.readouterr().out)["tracks"]) == 1


def test_explicit_site(write_fits, elements_file, pass_start, capsys):
    path = write_fits(DATE_OBS=pass_start.isot, EXPTIME=30.0)
    code = main(
        ["predict", str(path), "--elements", str(elements_file), "--site", "45,5,300", "--json"]
    )
    assert code == 0
    assert json.loads(capsys.readouterr().out)["site"]["lat_deg"] == 45.0


@pytest.mark.parametrize(
    ("extra", "message"),
    [
        ([], "give the site explicitly"),
        (["--site", "north"], "--site expects LAT,LON,HEIGHT"),
        (["--site", "95,0,0"], "out of range"),
    ],
)
def test_input_errors_exit_with_2(write_fits, elements_file, pass_start, capsys, extra, message):
    path = write_fits(DATE_OBS=pass_start.isot, EXPTIME=30.0)
    assert main(["predict", str(path), "--elements", str(elements_file), *extra]) == 2
    assert message in capsys.readouterr().err


def test_missing_element_file(image_on_satellite, tmp_path, capsys):
    missing = tmp_path / "missing.tle"
    assert main(["predict", str(image_on_satellite), "--elements", str(missing)]) == 2
    assert "missing.tle" in capsys.readouterr().err


def test_predict_png(image_on_satellite, elements_file, tmp_path):
    pytest.importorskip("matplotlib")
    png = tmp_path / "tracks.png"
    code = main(
        ["predict", str(image_on_satellite), "--elements", str(elements_file), "--png", str(png)]
    )
    assert code == 0
    assert png.read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
