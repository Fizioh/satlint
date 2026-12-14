import pytest
from astropy.time import Time

from satlint.elements import ElementsError, merge, parse_tle, to_tle

from .orbits import synthetic_elements


def test_parse_three_and_two_line_sets():
    a = synthetic_elements(70001, name="ALPHA")
    b = synthetic_elements(70002)
    text = f"ALPHA\n{a.line1}\n{a.line2}\n\n{b.line1}\n{b.line2}\n"
    sets = parse_tle(text, source="file")
    assert [(s.norad_id, s.name, s.source) for s in sets] == [
        (70001, "ALPHA", "file"),
        (70002, "70002", "file"),
    ]


def test_round_trip_and_epoch():
    es = synthetic_elements(epoch="2026-03-01T06:00:00")
    (back,) = parse_tle(to_tle([es]), source="file")
    assert back.line1 == es.line1
    assert back.epoch.isot == "2026-03-01T06:00:00.000"
    assert back.age_days(Time("2026-03-03T06:00:00", scale="utc")) == pytest.approx(2.0)


def test_celestrak_style_name_line_with_zero_prefix():
    es = synthetic_elements()
    (back,) = parse_tle(f"0 STARLINK-1007\n{es.line1}\n{es.line2}\n", source="x")
    assert back.name == "STARLINK-1007"


def test_incomplete_set_is_an_error():
    es = synthetic_elements()
    with pytest.raises(ElementsError, match="incomplete"):
        parse_tle(es.line1 + "\n", source="file")


def test_merge_keeps_one_set_per_object_and_later_wins():
    old = synthetic_elements(70001, source="celestrak")
    new = synthetic_elements(70001, source="celestrak-supplemental")
    other = synthetic_elements(70002, source="celestrak")
    merged = merge([old, other], [new])
    assert {(s.norad_id, s.source) for s in merged} == {
        (70001, "celestrak-supplemental"),
        (70002, "celestrak"),
    }


def test_alpha5_catalogue_numbers():
    es = synthetic_elements(70001)
    line1 = es.line1[:2] + "A1049" + es.line1[7:]
    line2 = es.line2[:2] + "A1049" + es.line2[7:]
    (back,) = parse_tle(f"NEW OBJECT\n{line1}\n{line2}\n", source="satchecker")
    assert back.norad_id == 101049
