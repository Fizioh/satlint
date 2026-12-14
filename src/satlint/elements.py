"""Orbital element sets (two-line elements) as satlint uses them.

Every element set keeps the source it came from, so that each prediction can say which
elements it used and how old they were at the time of the exposure.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import cached_property

from astropy.time import Time
from sgp4.api import Satrec


class ElementsError(ValueError):
    """An element set cannot be read."""


@dataclass(frozen=True)
class ElementSet:
    norad_id: int
    name: str
    line1: str
    line2: str
    source: str  # e.g. "celestrak", "celestrak-supplemental", "satchecker", "file"

    @cached_property
    def satrec(self) -> Satrec:
        return Satrec.twoline2rv(self.line1, self.line2)

    @property
    def epoch(self) -> Time:
        sat = self.satrec
        return Time(sat.jdsatepoch, sat.jdsatepochF, format="jd", scale="utc")

    def age_days(self, at: Time) -> float:
        """Signed age of the elements at ``at``: positive when the elements are older."""
        return float((at - self.epoch).to_value("day"))


def parse_tle(text: str, source: str) -> list[ElementSet]:
    """Parse two-line or three-line element sets (the name line is optional)."""
    lines = [line.rstrip() for line in text.splitlines() if line.strip()]
    sets: list[ElementSet] = []
    name = ""
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("1 ") and i + 1 < len(lines) and lines[i + 1].startswith("2 "):
            sets.append(_element_set(name, line, lines[i + 1], source))
            name = ""
            i += 2
            continue
        if line.startswith(("1 ", "2 ")):
            raise ElementsError(f"line {i + 1}: incomplete element set: {line[:30]!r}")
        name = line.removeprefix("0 ").strip()
        i += 1
    return sets


def _element_set(name: str, line1: str, line2: str, source: str) -> ElementSet:
    try:
        # sgp4 validates the format and decodes Alpha-5 numbers ("A1049" is 101049),
        # used for objects numbered above 99999.
        norad_id = int(Satrec.twoline2rv(line1, line2).satnum)
    except (ValueError, IndexError) as exc:
        raise ElementsError(f"invalid element set {line1[:20]!r}: {exc}") from exc
    return ElementSet(norad_id, name or str(norad_id), line1, line2, source)


def merge(*groups: Iterable[ElementSet]) -> list[ElementSet]:
    """One element set per object; later groups override earlier ones."""
    by_id: dict[int, ElementSet] = {}
    for group in groups:
        for es in group:
            by_id[es.norad_id] = es
    return list(by_id.values())


def to_tle(sets: Iterable[ElementSet]) -> str:
    return "".join(f"{es.name}\n{es.line1}\n{es.line2}\n" for es in sets)
