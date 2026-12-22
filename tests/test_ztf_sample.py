import importlib.util
from pathlib import Path

spec = importlib.util.spec_from_file_location(
    "ztf_sample", Path(__file__).parents[1] / "scripts" / "ztf_sample.py"
)
ztf_sample = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ztf_sample)


def test_image_url_follows_the_irsa_layout():
    row = {
        "filefracday": "20250104165382",
        "field": "695",
        "filtercode": "zr",
        "ccdid": "11",
        "imgtypecode": "o",
        "qid": "3",
    }
    assert ztf_sample.image_url(row) == (
        "https://irsa.ipac.caltech.edu/ibe/data/ztf/products/sci/2025/0104/165382/"
        "ztf_20250104165382_000695_zr_c11_o_q3_sciimg.fits"
    )


def test_the_twilight_sample_restricts_the_hours(monkeypatch):
    import io
    import urllib.parse

    urls = []

    def fake_open(url):
        urls.append(url)
        return io.BytesIO(b"obsjd,obsdate\n2460680.1,x\n2460679.6,y\n")

    monkeypatch.setattr(ztf_sample, "_open", fake_open)
    _, start, end, hours = ztf_sample.SAMPLES["twilight"]
    rows = ztf_sample.search(345.0, 20.0, start, end, hours)
    assert [r["obsdate"] for r in rows] == ["y", "x"]  # sorted by time
    where = urllib.parse.parse_qs(urllib.parse.urlparse(urls[0]).query)["WHERE"][0]
    assert "between 0.555 and 0.604" in where and "infobits=0" in where
    ztf_sample.search(10.0, 40.0)
    assert "between" not in urllib.parse.parse_qs(urllib.parse.urlparse(urls[1]).query)["WHERE"][0]


def test_a_search_that_times_out_is_retried(monkeypatch):
    calls = []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise OSError("timed out")
        return ["row"]

    monkeypatch.setattr(ztf_sample.time, "sleep", lambda s: None)
    assert ztf_sample._retry(flaky) == ["row"]
    assert len(calls) == 3
