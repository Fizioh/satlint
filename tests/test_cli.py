import json

import pytest

from satlint import __version__
from satlint.cli import main

from .test_predict import SAT


def test_version(capsys):
    with pytest.raises(SystemExit) as exc:
        main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"satlint {__version__}"


def test_no_command_prints_help(capsys):
    assert main([]) == 0
    assert "usage: satlint" in capsys.readouterr().out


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


def _with_streak_on_the_prediction(path, elements_file, shift_px=0.0):
    """Fill the image with noise and paint the predicted streak, shifted across the track."""
    from astropy.io import fits

    from satlint.elements import parse_tle
    from satlint.fits import read_exposure
    from satlint.predict import predict

    from .test_detect import add_streak, noisy_image

    exposure = read_exposure(path)
    (track,) = predict(exposure, parse_tle(elements_file.read_text(), "file"))
    seg = track.segments[0]
    x0, y0 = seg.x0, seg.y0
    x1, y1 = track.segments[-1].x1, track.segments[-1].y1
    n = ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** 0.5
    nx, ny = -(y1 - y0) / n * shift_px, (x1 - x0) / n * shift_px
    image = add_streak(noisy_image(exposure.shape), x0 + nx, y0 + ny, x1 + nx, y1 + ny, 60.0)
    with fits.open(path, mode="update") as hdul:
        hdul[0].data = image.astype("float32")
    return track


def test_lint_matches_the_detected_streak_and_writes_a_mask(
    image_on_satellite, elements_file, tmp_path, capsys
):
    pytest.importorskip("skimage")
    from astropy.io import fits

    _with_streak_on_the_prediction(image_on_satellite, elements_file, shift_px=4.0)
    mask = tmp_path / "mask.fits"
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file)]
    assert main([*args, "--json", "--mask", str(mask)]) == 0
    report = json.loads(capsys.readouterr().out)
    (s,) = report["streaks"]
    assert s["status"] == "matched"
    assert s["norad_id"] == 70001
    assert 2 < s["offset_px"] < 7
    assert report["not_detected"] == []
    with fits.open(mask) as hdul:
        assert hdul[0].data.shape == (1000, 1000)
        assert hdul[0].data.sum() > 5000
        assert hdul[0].header["CTYPE1"] == "RA---TAN"

    assert main(args) == 0
    assert "1 streaks detected, 1 matched with a known object" in capsys.readouterr().out


def test_lint_writes_the_catalogue(image_on_satellite, elements_file, tmp_path, capsys):
    pytest.importorskip("skimage")
    from astropy.table import Table

    _with_streak_on_the_prediction(image_on_satellite, elements_file, shift_px=4.0)
    out = tmp_path / "streaks.vot"
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file)]
    assert main([*args, "--catalog", str(out)]) == 0
    table = Table.read(out)
    assert list(table["status"]) == ["matched"]
    assert int(table["norad_id"][0]) == 70001


def test_lint_flags_a_streak_off_every_prediction(image_on_satellite, elements_file, capsys):
    pytest.importorskip("skimage")
    _with_streak_on_the_prediction(image_on_satellite, elements_file, shift_px=80.0)
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file), "--json"]
    assert main(args) == 0
    report = json.loads(capsys.readouterr().out)
    assert [s["status"] for s in report["streaks"]] == ["unmatched"]
    assert report["not_detected"] == [70001]


def test_lint_unknown_detector_is_an_input_error(image_on_satellite, elements_file, capsys):
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file)]
    assert main([*args, "--detector", "nope"]) == 2
    assert "unknown detector" in capsys.readouterr().err


def test_lint_finds_a_faint_trail_along_its_prediction(image_on_satellite, elements_file, capsys):
    pytest.importorskip("skimage")
    import numpy as np
    from astropy.io import fits

    _with_streak_on_the_prediction(image_on_satellite, elements_file, shift_px=6.0)
    with fits.open(image_on_satellite, mode="update") as hdul:
        # Bring the trail down to 1.2 sigma per pixel: invisible to the Hough detector.
        noise = hdul[0].data - 1000.0
        hdul[0].data = (1000.0 + noise * 0.2).astype("float32")  # 60 * 0.2 = 12 over 10 noise
        rng = np.random.default_rng(9)
        hdul[0].data += rng.normal(0.0, 9.8, hdul[0].data.shape).astype("float32")
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file), "--json"]
    assert main([*args, "--no-guided"]) == 0
    assert json.loads(capsys.readouterr().out)["streaks"] == []
    assert main(args) == 0
    (s,) = json.loads(capsys.readouterr().out)["streaks"]
    assert s["status"] == "matched"
    assert s["detector"] == "matched-filter"
    assert s["norad_id"] == 70001


def test_lint_ignores_a_bleed_trail_when_the_header_gives_the_saturation(
    image_on_satellite, elements_file, capsys
):
    pytest.importorskip("skimage")
    from astropy.io import fits

    from .test_detect import add_star, noisy_image

    with fits.open(image_on_satellite, mode="update") as hdul:
        image = add_star(noisy_image(hdul[0].data.shape), 700, 300, peak=3000.0, sigma=3.0)
        image[150:450, 699:702] = 5000.0  # a saturated star's bleed trail
        hdul[0].data = image.clip(None, 5000.0).astype("float32")
    args = ["lint", str(image_on_satellite), "--elements", str(elements_file), "--json"]
    assert main([*args, "--no-guided"]) == 0
    assert json.loads(capsys.readouterr().out)["streaks"]  # without SATURATE: a false streak
    with fits.open(image_on_satellite, mode="update") as hdul:
        hdul[0].header["SATURATE"] = 5000.0
    assert main(args) == 0
    assert json.loads(capsys.readouterr().out)["streaks"] == []


def test_the_match_tolerance_is_in_arcseconds_by_default(image_on_satellite):
    from satlint.fits import read_exposure
    from satlint.run import match_tolerance_px

    exposure = read_exposure(image_on_satellite)  # 3 arcsec per pixel
    assert abs(match_tolerance_px(exposure) - 20.0 / 3.0) < 1e-6
    assert abs(match_tolerance_px(exposure, 60.0) - 20.0) < 1e-6
