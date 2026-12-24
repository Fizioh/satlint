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
    assert len(prediction_sample.DECAM_POSITIONS) * len(prediction_sample.DECAM_DATES) == 50
