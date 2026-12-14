import numpy as np
import pytest
from astropy.time import Time

from satlint.detect import Streak
from satlint.match import match, streak_mask
from satlint.predict import Segment, Track

T = Time("2026-03-01T00:00:00")


def track(norad_id, x0, y0, x1, y1, sunlit=True):
    return Track(
        norad_id, f"SAT {norad_id}", "test", T, 0.5, sunlit, [Segment(x0, y0, x1, y1, T, T)]
    )


def streak(x0, y0, x1, y1, snr=50.0):
    return Streak(x0, y0, x1, y1, snr, "test")


def test_streak_along_the_track_matches_even_when_shifted_along_it():
    t = track(1, 0, 100, 1000, 100)
    s = streak(600, 105, 990, 103)  # same line, later than predicted, 5 px across
    (m,) = match([t], [s])
    assert m.status == "matched"
    assert m.offset_px == 5
    assert m.angle_diff_deg < 1


def test_far_or_crossing_streaks_do_not_match():
    t = track(1, 0, 100, 1000, 100)
    statuses = [m.status for m in match([t], [streak(0, 200, 1000, 200), streak(500, 0, 500, 900)])]
    assert statuses == ["unmatched", "unmatched", "not detected"]


def test_each_streak_goes_to_its_closest_track():
    near = track(1, 0, 100, 1000, 100)
    other = track(2, 0, 112, 1000, 112)
    result = match([other, near], [streak(0, 102, 1000, 102), streak(0, 113, 1000, 113)])
    assert [(m.track.norad_id, m.status) for m in result] == [(2, "matched"), (1, "matched")]


def test_mask_covers_the_streak_band():
    mask = streak_mask((50, 100), [streak(10, 20, 90, 20)], half_width_px=2)
    assert mask.dtype == np.uint8
    assert mask[20, 50] == 1 and mask[22, 50] == 1 and mask[23, 50] == 0
    assert mask[20, 5] == 0
    assert mask.sum() == 5 * 85


def _image(tmp_path, dq=None):
    from astropy.io import fits

    hdus = [fits.PrimaryHDU(np.zeros((50, 100), dtype=np.float32))]
    if dq is not None:
        hdus.append(fits.ImageHDU(dq, name="DQ"))
    path = tmp_path / "image.fits"
    fits.HDUList(hdus).writeto(path)
    return path


def test_write_dq_adds_an_extension_when_there_is_none(tmp_path):
    from astropy.io import fits

    from satlint.match import write_dq

    path = _image(tmp_path)
    mask = streak_mask((50, 100), [streak(10, 20, 90, 20)], half_width_px=2)
    assert "added" in write_dq(path, 0, mask)
    with fits.open(path) as hdul:
        assert hdul["DQ"].data[20, 50] == 16384
        assert hdul["DQ"].data[30, 50] == 0


def test_write_dq_keeps_the_other_bits(tmp_path):
    from astropy.io import fits

    from satlint.match import write_dq

    path = _image(tmp_path, dq=np.full((50, 100), 4, dtype=np.int16))
    mask = streak_mask((50, 100), [streak(10, 20, 90, 20)], half_width_px=2)
    assert "existing" in write_dq(path, 0, mask, bit=1024)
    with fits.open(path) as hdul:
        assert hdul["DQ"].data[20, 50] == 4 | 1024
        assert hdul["DQ"].data[30, 50] == 4
        assert len(hdul) == 2
    with pytest.raises(ValueError, match="power of two"):
        write_dq(path, 0, mask, bit=3)
    with pytest.raises(ValueError, match="cannot be set"):
        write_dq(path, 0, mask, bit=1 << 20)


def test_write_dq_uses_the_dq_of_the_same_chip(tmp_path):
    from astropy.io import fits

    from satlint.match import write_dq

    shape = (50, 100)
    hdus = [fits.PrimaryHDU()]
    for ver in (1, 2):
        hdus += [
            fits.ImageHDU(np.zeros(shape, np.float32), name="SCI", ver=ver),
            fits.ImageHDU(np.zeros(shape, np.int16), name="DQ", ver=ver),
        ]
    path = tmp_path / "chips.fits"
    fits.HDUList(hdus).writeto(path)
    mask = streak_mask(shape, [streak(10, 20, 90, 20)], half_width_px=2)
    write_dq(path, 3, mask)  # SCI,2
    with fits.open(path) as hdul:
        assert hdul["DQ", 1].data.sum() == 0
        assert hdul["DQ", 2].data[20, 50] == 16384


def test_write_dq_leaves_a_scaled_image_as_it_was(tmp_path):
    from astropy.io import fits

    from satlint.match import write_dq

    raw = np.arange(5000, dtype=np.int16).reshape(50, 100)
    hdu = fits.PrimaryHDU(raw)
    hdu.header["BSCALE"], hdu.header["BZERO"] = 0.37, 12.3
    path = tmp_path / "scaled.fits"
    hdu.writeto(path)
    write_dq(path, 0, streak_mask((50, 100), [streak(10, 20, 90, 20)]))
    with fits.open(path, do_not_scale_image_data=True) as hdul:
        assert hdul[0].header["BITPIX"] == 16
        assert hdul[0].header["BSCALE"] == 0.37
        assert np.array_equal(hdul[0].data, raw)
        assert hdul["DQ"].data[20, 50] == 16384


def test_write_dq_on_unsigned_dq(tmp_path):
    from astropy.io import fits

    from satlint.match import write_dq

    path = _image(tmp_path, dq=np.full((50, 100), 4, dtype=np.uint16))
    write_dq(path, 0, streak_mask((50, 100), [streak(10, 20, 90, 20)], half_width_px=2))
    with fits.open(path) as hdul:
        assert hdul["DQ"].data.dtype.kind == "u"
        assert hdul["DQ"].data[20, 50] == 4 | 16384
        assert hdul["DQ"].data[30, 50] == 4
