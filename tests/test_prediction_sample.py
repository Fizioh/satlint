import importlib.util
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))
spec = importlib.util.spec_from_file_location("prediction_sample", SCRIPTS / "prediction_sample.py")
prediction_sample = importlib.util.module_from_spec(spec)
spec.loader.exec_module(prediction_sample)


def track(norad, x0, y0, x1, y1, sunlit=True):
    return {
        "norad_id": norad,
        "name": f"SAT {norad}",
        "sunlit": sunlit,
        "segments": [{"x0": x0, "y0": y0, "x1": x1, "y1": y1}],
    }


def streak(x0, y0, x1, y1):
    return {"x0": x0, "y0": y0, "x1": x1, "y1": y1}


def test_the_gate_keeps_a_streak_with_exactly_one_sunlit_prediction_near_it():
    s = streak(100, 150, 900, 150)  # 150 px from the first track, same direction
    report = {"tracks": [track(1, 0, 0, 1000, 0)], "streaks": [s]}
    assert [c["track"]["norad_id"] for c in prediction_sample.candidates(report)] == [1]


def test_the_gate_drops_far_tilted_ambiguous_or_shadowed_predictions():
    s = streak(100, 150, 900, 150)
    far = {"tracks": [track(1, 0, 400, 1000, 400)], "streaks": [s]}
    tilted = {"tracks": [track(1, 0, 150, 1000, 250)], "streaks": [s]}  # about 5.7 degrees
    two = {"tracks": [track(1, 0, 0, 1000, 0), track(2, 0, 300, 1000, 300)], "streaks": [s]}
    dark = {"tracks": [track(1, 0, 0, 1000, 0, sunlit=False)], "streaks": [s]}
    for report in (far, tilted, two, dark):
        assert prediction_sample.candidates(report) == []


def test_the_samples_are_fixed_by_pointing_and_date():
    assert len(prediction_sample.ZTF_POSITIONS) * len(prediction_sample.ZTF_DATES_JD) == 200
    nights = prediction_sample.DECAM_NIGHTS
    assert len(nights) == 50 and nights[0] == "2025-01-06" and nights[-1] == "2025-12-15"


START, END = "2025-01-01T00:00:00.000", "2025-01-01T00:00:10.000"


def test_offsets_across_and_along_the_track():
    t = track(1, 0, 0, 1000, 0)
    t.update(enters=START, leaves=END, elements={"age_days": 0.5})
    report = {
        "exposure": {"start": START, "end": END, "exptime_s": 10.0},
        "tracks": [t],
        "streaks": [],
    }
    # 4 px to the side of the track, starting and ending 50 px later: 0.5 s at 100 px/s.
    cand = {"streak": streak(50, 4, 1050, 4), "track": t}
    o = prediction_sample.offsets(report, cand)
    assert abs(abs(o["cross_px"]) - 4.0) < 1e-9 and abs(o["cross_max_px"] - 4.0) < 1e-9
    assert abs(o["along_s"] - 0.5) < 1e-9 and o["age_days"] == 0.5
    t["enters"] = "2025-01-01T00:00:03.000"  # comes in through an edge: no along-track offset
    assert prediction_sample.offsets(report, cand)["along_s"] is None


def test_measure_uses_only_the_candidates_kept_by_eye(tmp_path):
    import json

    t = track(1, 0, 0, 1000, 0)
    t.update(enters=START, leaves=END, elements={"age_days": 0.5})
    exposure = {"start": START, "end": END, "exptime_s": 10.0}
    report = {"exposure": exposure, "tracks": [t], "streaks": [streak(0, 4, 1000, 4)]}
    for name in ("a", "b"):
        (tmp_path / f"{name}.json").write_text(json.dumps(report))
    tsv = tmp_path / "candidates.tsv"
    header = "\t".join(prediction_sample.CANDIDATE_FIELDS)
    rows = [
        "a\t0\t1\tSAT 1\ta_candidate0.png\tztf\t1.0\tyes",
        "b\t0\t1\tSAT 1\tb_candidate0.png\tztf\t1.0\tno",
    ]
    tsv.write_text("\n".join([header, *rows]) + "\n")
    table = prediction_sample.measure([tsv], [tmp_path])
    assert "### ztf (1 reference trails)" in table
    assert "| all | 1 | 4.0 / 4.0 / 4.0 | 1 | 0.0 / 0.0 / 0.0 |" in table


def pos(ra, dec, second):
    return {"ra": ra, "dec": dec, "julian_date": 2460676.5 + second / 86400}


def test_compare_counts_objects_inside_the_image_only(tmp_path):
    import json

    from astropy.wcs import WCS

    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [50.5, 50.5]
    w.wcs.cdelt = [-1 / 3600, 1 / 3600]  # 100 x 100 px of 1 arcsec
    report = {
        "shape": [100, 100],
        "site": {"lat_deg": 33.0, "lon_deg": -117.0, "height_m": 1700.0},
        "exposure": {"start": "2025-01-01T00:00:00.000", "exptime_s": 30.0},
        "tracks": [{"norad_id": 1}, {"norad_id": 2}],
    }
    (tmp_path / "img.json").write_text(json.dumps(report))
    (tmp_path / "img.header.txt").write_text(w.to_header().tostring(sep="\n"))
    asked = []

    def fetch(url, params):
        asked.append(params)
        return {
            "data": {
                "satellites": {
                    "A (1)": {"norad_id": 1, "positions": [pos(10.0, 20.0, 0)]},
                    "C (3)": {"norad_id": 3, "positions": [pos(10.0, 20.005, 0)]},
                    "D (4)": {"norad_id": 4, "positions": [pos(10.0, 20.5, 0)]},  # outside
                    # Crosses the image between two samples, one second apart.
                    "E (5)": {"norad_id": 5, "positions": [pos(10.0, 19.9, 0), pos(10.0, 20.1, 1)]},
                }
            }
        }

    table = prediction_sample.compare([tmp_path], fetch=fetch)
    assert "| both | 1 |" in table and "| satlint only | 1 |" in table
    assert "| SatChecker only | 2 |" in table and "Share predicted by both: 0.250" in table
    assert asked[0]["duration"] == 30.0 and abs(asked[0]["ra"] - 10.0) < 1e-6


def test_protocol_1_1_puts_the_gate_on_the_sky():
    assert prediction_sample.gate_px("1.0", 0.263) == 200.0
    assert abs(prediction_sample.gate_px("1.1", 0.263) - 200.0 / 0.263) < 1e-9  # DECam
    s = streak(100, 340, 900, 340)  # 340 px from the track: about 89 arcsec on DECam
    report = {"tracks": [track(1, 0, 0, 1000, 0)], "streaks": [s]}
    assert prediction_sample.candidates(report, prediction_sample.gate_px("1.0", 0.263)) == []
    assert len(prediction_sample.candidates(report, prediction_sample.gate_px("1.1", 0.263))) == 1


def test_compare_asks_in_windows_and_splits_a_capped_answer(tmp_path):
    from astropy.wcs import WCS

    w = WCS(naxis=2)
    w.wcs.ctype = ["RA---TAN", "DEC--TAN"]
    w.wcs.crval = [10.0, 20.0]
    w.wcs.crpix = [50.5, 50.5]
    w.wcs.cdelt = [-1 / 3600, 1 / 3600]
    report = {
        "shape": [100, 100],
        "site": {"lat_deg": 33.0, "lon_deg": -117.0, "height_m": 1700.0},
        "exposure": {"start": "2025-01-01T00:00:00.000", "exptime_s": 120.0},
        "tracks": [],
    }
    asked = []

    def fetch(url, params):
        asked.append(params["duration"])
        capped = params["duration"] > 30  # pretend long windows hit the cap
        sats = {} if capped else {"A (1)": {"norad_id": 1, "positions": [pos(10.0, 20.0, 0)]}}
        return {"data": {"total_position_results": 1000 if capped else 1, "satellites": sats}}

    header = w.to_header().tostring(sep="\n")
    assert prediction_sample.satchecker_objects(report, header, fetch) == {1}
    assert asked.count(60.0) == 2 and all(d <= 30.0 for d in asked if d != 60.0)
