"""Where orbital elements come from, with a local cache.

- An exposure taken within 3 days of now uses current elements from CelesTrak (the active
  catalogue), with CelesTrak's operator-based supplemental elements for Starlink replacing
  the general ones for the same objects.
- Any other exposure uses historical elements from the IAU CPS SatChecker service, which
  returns, for each object, the element set nearest to the epoch within 14 days.
- For a recent exposure, when CelesTrak and SatChecker both fail, current elements come from
  Space-Track.org if ``SPACETRACK_USER`` and ``SPACETRACK_PASSWORD`` are set (free account).

Downloads are cached under ``<data dir>/elements/``: CelesTrak and Space-Track files for
6 hours, SatChecker files forever once the epoch is more than 14 days old (until then a
newer element set can still be published, so the copy is kept 6 hours).
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import httpx
from astropy.time import Time

from . import __version__
from .elements import ElementsError, ElementSet, merge, parse_tle, to_tle

SATCHECKER_URL = "https://satchecker.cps.iau.org/tools/tles-at-epoch/"
CELESTRAK_ACTIVE_URL = "https://celestrak.org/NORAD/elements/gp.php?GROUP=active&FORMAT=tle"
CELESTRAK_STARLINK_URL = (
    "https://celestrak.org/NORAD/elements/supplemental/sup-gp.php?FILE=starlink&FORMAT=tle"
)

SPACETRACK_LOGIN_URL = "https://www.space-track.org/ajaxauth/login"
# Current elements of every object on orbit, as Space-Track recommends querying them.
SPACETRACK_GP_URL = (
    "https://www.space-track.org/basicspacedata/query/class/gp/decay_date/null-val"
    "/epoch/%3Enow-30/orderby/norad_cat_id/format/3le"
)

RECENT_DAYS = 3.0  # an exposure this close to now uses current elements
SATCHECKER_WINDOW_DAYS = 14.0  # SatChecker returns the nearest set within this many days
CELESTRAK_CACHE_SECONDS = 6 * 3600
TIMEOUT_SECONDS = 120.0
RETRY_WAIT_SECONDS = 5.0
USER_AGENT = f"satlint/{__version__} (+https://github.com/Fizioh/satlint)"


class SourceError(RuntimeError):
    """Orbital elements cannot be downloaded or read from a source."""


def data_dir() -> Path:
    """``$SATLINT_DATA_DIR``, or ``~/.cache/satlint``."""
    env = os.environ.get("SATLINT_DATA_DIR")
    return Path(env).expanduser() if env else Path.home() / ".cache" / "satlint"


def elements_for(
    t: Time,
    *,
    client: httpx.Client | None = None,
    now: Time | None = None,
    cache_dir: Path | None = None,
) -> list[ElementSet]:
    """Orbital elements suited to an exposure taken at ``t``."""
    now = now if now is not None else Time.now()
    cache = (cache_dir if cache_dir is not None else data_dir()) / "elements"
    own_client = client is None
    if client is None:
        client = httpx.Client(timeout=TIMEOUT_SECONDS, headers={"User-Agent": USER_AGENT})
    try:
        if abs((t - now).to_value("day")) <= RECENT_DAYS:
            try:
                return _celestrak(client, cache)
            except SourceError as celestrak_error:
                try:
                    return _satchecker(client, cache, t, now)
                except SourceError as satchecker_error:
                    errors = f"{celestrak_error}; fallback also failed: {satchecker_error}"
                    if not _spacetrack_credentials():
                        raise SourceError(errors) from satchecker_error
                    try:
                        return _spacetrack(client, cache)
                    except SourceError as spacetrack_error:
                        raise SourceError(f"{errors}; {spacetrack_error}") from spacetrack_error
        try:
            return _satchecker(client, cache, t, now)
        except SourceError as exc:
            raise SourceError(
                f"{exc}. The exposure is more than {RECENT_DAYS:g} days from now, so it needs "
                "historical elements: current elements cannot predict an exposure older than "
                "about 14 days, because their errors grow by kilometres per day."
            ) from exc
    finally:
        if own_client:
            client.close()


def _celestrak(client: httpx.Client, cache: Path) -> list[ElementSet]:
    active = _cached_or_download(
        client, cache / "celestrak-active.tle", CELESTRAK_ACTIVE_URL, "celestrak"
    )
    starlink = _cached_or_download(
        client,
        cache / "celestrak-supplemental-starlink.tle",
        CELESTRAK_STARLINK_URL,
        "celestrak-supplemental",
    )
    return merge(active, starlink)


def _cached_or_download(
    client: httpx.Client, path: Path, url: str, source: str
) -> list[ElementSet]:
    age_s = time.time() - path.stat().st_mtime if path.exists() else None
    if age_s is not None and age_s < CELESTRAK_CACHE_SECONDS:
        return parse_tle(path.read_text(), source)
    try:
        text = _get(client, url, source).text
    except SourceError:
        # CelesTrak refuses repeated downloads (HTTP 403); an older copy is still usable.
        if age_s is not None and age_s < RECENT_DAYS * 86400:
            return parse_tle(path.read_text(), source)
        raise
    try:
        sets = parse_tle(text, source)
    except ElementsError as exc:
        raise SourceError(f"{source}: cannot read the response of {url}: {exc}") from exc
    if not sets:
        raise SourceError(f"{source}: no element set in the response of {url}")
    _write(path, sets)
    return sets


def _spacetrack_credentials() -> tuple[str, str] | None:
    user = os.environ.get("SPACETRACK_USER")
    password = os.environ.get("SPACETRACK_PASSWORD")
    return (user, password) if user and password else None


def _spacetrack(client: httpx.Client, cache: Path) -> list[ElementSet]:
    path = cache / "spacetrack-gp.tle"
    if path.exists() and time.time() - path.stat().st_mtime < CELESTRAK_CACHE_SECONDS:
        return parse_tle(path.read_text(), "spacetrack")
    user, password = _spacetrack_credentials()
    try:
        login = client.post(
            SPACETRACK_LOGIN_URL,
            data={"identity": user, "password": password},
            headers={"User-Agent": USER_AGENT},
            timeout=TIMEOUT_SECONDS,
        )
        login.raise_for_status()
    except httpx.HTTPError as exc:
        # The message never contains the password: httpx does not echo form data.
        raise SourceError(f"spacetrack: login failed: {exc}") from exc
    if "Failed" in login.text:
        raise SourceError(
            "spacetrack: login refused; check SPACETRACK_USER and SPACETRACK_PASSWORD"
        )
    response = _get(client, SPACETRACK_GP_URL, "spacetrack")
    try:
        sets = parse_tle(response.text, "spacetrack")
    except ElementsError as exc:
        raise SourceError(f"spacetrack: cannot read the response: {exc}") from exc
    if not sets:
        raise SourceError("spacetrack: no element set in the response")
    _write(path, sets)
    return sets


def _satchecker(client: httpx.Client, cache: Path, t: Time, now: Time) -> list[ElementSet]:
    jd = round(float(t.utc.jd), 2)
    path = cache / f"satchecker-{jd:.2f}.tle"
    # The element set nearest to an epoch less than 14 days ago can still be replaced by a
    # newer one published since: such a copy is kept 6 hours, an older epoch's forever.
    settled = (now - t).to_value("day") > SATCHECKER_WINDOW_DAYS
    if path.exists() and (settled or time.time() - path.stat().st_mtime < CELESTRAK_CACHE_SECONDS):
        return parse_tle(path.read_text(), "satchecker")
    # The text format returns every object in one response (about 4 MB, a few seconds),
    # where the JSON format needs one request per page of results.
    params = {"epoch": f"{jd:.2f}", "format": "txt", "before_only": "false"}
    response = _get(client, SATCHECKER_URL, "satchecker", params)
    try:
        sets = merge(parse_tle(response.text, "satchecker"))
    except ElementsError as exc:
        raise SourceError(f"satchecker: cannot read the response of {response.url}: {exc}") from exc
    if not sets:
        raise SourceError(f"satchecker: no element set within 14 days of JD {jd:.2f}")
    _write(path, sets)
    return sets


def _get(client: httpx.Client, url: str, source: str, params: dict | None = None) -> httpx.Response:
    def get() -> httpx.Response:
        return client.get(
            url, params=params, headers={"User-Agent": USER_AGENT}, timeout=TIMEOUT_SECONDS
        )

    try:
        # One retry after a timeout, a dropped connection or a gateway error: SatChecker
        # sometimes answers slowly, closes the connection mid-response or returns 502.
        try:
            response = get()
        except httpx.TransportError:
            time.sleep(RETRY_WAIT_SECONDS)
            response = get()
        else:
            if response.status_code in (502, 503, 504):
                time.sleep(RETRY_WAIT_SECONDS)
                response = get()
        response.raise_for_status()
    except httpx.HTTPStatusError as exc:
        hint = ""
        if exc.response.status_code == 403 and source.startswith("celestrak"):
            hint = (
                " (CelesTrak refuses repeated downloads of the same data; satlint keeps a "
                "copy for 6 hours in its cache, so wait before trying again)"
            )
        raise SourceError(f"{source}: request to {url} failed: {exc}{hint}") from exc
    except httpx.HTTPError as exc:
        raise SourceError(f"{source}: request to {url} failed: {exc}") from exc
    return response


def _write(path: Path, sets: list[ElementSet]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(to_tle(sets))
    tmp.replace(path)
