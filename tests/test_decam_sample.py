import importlib.util
import io
import json
import sys
from pathlib import Path

SCRIPTS = Path(__file__).parents[1] / "scripts"
sys.path.insert(0, str(SCRIPTS))  # decam_sample imports ztf_sample, as when run from scripts/
spec = importlib.util.spec_from_file_location("decam_sample", SCRIPTS / "decam_sample.py")
decam_sample = importlib.util.module_from_spec(spec)
spec.loader.exec_module(decam_sample)


def test_the_query_asks_for_public_calibrated_decam_images_near_the_position():
    body = decam_sample.query(150.1, 2.2)
    search = {f[0]: f[1:] for f in body["search"]}
    assert search["instrument"] == ["decam"] and search["proc_type"] == ["instcal"]
    assert search["ra_center"] == [149.1, 151.1]
    assert search["caldat"] == ["2025-04-01", "2025-12-31"]
    assert "release_date" in search and "md5sum" in body["outfields"]


def test_search_drops_the_result_header_sorts_by_time_and_keeps_one_file_per_exposure(monkeypatch):
    answer = [
        {"META": {"endpoint": "adv_search/find"}, "PARAMETERS": {}, "HEADER": {}},
        {
            "md5sum": "b",
            "dateobs_center": "2025-05-02T01:00:00",
            "archive_filename": "x_v1.fits.fz",
        },
        {
            "md5sum": "a2",
            "dateobs_center": "2025-04-03T01:00:00",
            "archive_filename": "y_v1.fits.fz",
        },
        {
            "md5sum": "a1",
            "dateobs_center": "2025-04-03T01:00:00",
            "archive_filename": "y_rm.fits.fz",
        },
    ]
    requests = []

    def fake_urlopen(request, timeout):
        requests.append(request)
        return io.BytesIO(json.dumps(answer).encode())

    monkeypatch.setattr(decam_sample.urllib.request, "urlopen", fake_urlopen)
    # Sorted by time, one file per exposure (the first by file name).
    assert [r["md5sum"] for r in decam_sample.search(150.1, 2.2)] == ["a1", "b"]
    assert requests[0].full_url.endswith("/api/adv_search/find/?rectype=file&limit=200")
    assert json.loads(requests[0].data)["search"][0] == ["instrument", "decam"]


def test_only_the_primary_header_and_the_first_ccd_are_downloaded():
    url = decam_sample.image_url({"md5sum": "0123abcd"})
    assert url == "https://astroarchive.noirlab.edu/api/retrieve/0123abcd/?hdus=0,1"


def test_the_query_can_leave_the_position_open():
    search = {
        f[0]: f[1:] for f in decam_sample.query(None, None, "2025-01-06", "2025-01-06")["search"]
    }
    assert "ra_center" not in search and search["caldat"] == ["2025-01-06", "2025-01-06"]
