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
