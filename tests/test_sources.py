import os
import time
from pathlib import Path

import httpx
import pytest
from astropy.time import Time

from satlint.elements import to_tle
from satlint.sources import SourceError, data_dir, elements_for

from .orbits import synthetic_elements

NOW = Time("2026-03-10T00:00:00", scale="utc")
RECENT = Time("2026-03-09T03:00:00", scale="utc")
OLD = Time("2025-06-01T00:00:00", scale="utc")


def satchecker_text(sets):
    return to_tle(sets)


class Fake:
    """An httpx transport that answers from a function and records every request."""

    def __init__(self, handler):
        self.handler = handler
        self.requests: list[httpx.Request] = []

    def client(self) -> httpx.Client:
        def respond(request):
            self.requests.append(request)
            return self.handler(request)

        return httpx.Client(transport=httpx.MockTransport(respond))

    def hosts(self) -> list[str]:
        return [r.url.host for r in self.requests]


def celestrak_handler(active, starlink):
    def handler(request):
        if "sup-gp.php" in request.url.path:
            return httpx.Response(200, text=to_tle(starlink))
        if "gp.php" in request.url.path:
            return httpx.Response(200, text=to_tle(active))
        return httpx.Response(404)

    return handler


def test_recent_exposure_merges_celestrak_and_supplemental(tmp_path):
    active = [synthetic_elements(70001), synthetic_elements(70002)]
    starlink = [synthetic_elements(70001, raan_deg=200.0)]
    fake = Fake(celestrak_handler(active, starlink))

    sets = elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)

    by_id = {es.norad_id: es for es in sets}
    assert {i: es.source for i, es in by_id.items()} == {
        70001: "celestrak-supplemental",
        70002: "celestrak",
    }
    assert by_id[70001].line2 == starlink[0].line2
    assert fake.requests[0].headers["User-Agent"].startswith("satlint/")
    assert (tmp_path / "elements" / "celestrak-active.tle").exists()
    assert (tmp_path / "elements" / "celestrak-supplemental-starlink.tle").exists()


def test_old_exposure_reads_satchecker_in_one_request(tmp_path):
    all_sets = [synthetic_elements(70001 + i) for i in range(5)]

    def handler(request):
        params = request.url.params
        assert params["format"] == "txt"
        assert params["before_only"] == "false"
        assert float(params["epoch"]) == pytest.approx(OLD.jd, abs=0.01)
        return httpx.Response(200, text=satchecker_text(all_sets))

    fake = Fake(handler)
    sets = elements_for(OLD, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 1
    assert sorted(es.norad_id for es in sets) == [70001, 70002, 70003, 70004, 70005]
    assert {es.source for es in sets} == {"satchecker"}


def test_satchecker_empty_answer_is_a_source_error(tmp_path):
    fake = Fake(lambda request: httpx.Response(200, text=""))
    with pytest.raises(SourceError, match="no element set"):
        elements_for(OLD, client=fake.client(), now=NOW, cache_dir=tmp_path)


def test_satchecker_cache_is_reused(tmp_path):
    def handler(request):
        return httpx.Response(200, text=satchecker_text([synthetic_elements(70001)]))

    fake = Fake(handler)
    first = elements_for(OLD, client=fake.client(), now=NOW, cache_dir=tmp_path)
    second = elements_for(OLD, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 1
    assert [es.line1 for es in second] == [es.line1 for es in first]
    assert second[0].source == "satchecker"


def test_satchecker_copy_of_a_recent_epoch_expires_after_6_hours(tmp_path):
    # Ten days ago: a newer element set may still be published within the 14-day window.
    ten_days_ago = Time("2026-02-28T00:00:00", scale="utc")

    def handler(request):
        return httpx.Response(200, text=satchecker_text([synthetic_elements(70001)]))

    fake = Fake(handler)
    elements_for(ten_days_ago, client=fake.client(), now=NOW, cache_dir=tmp_path)
    elements_for(ten_days_ago, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 1
    old = time.time() - 7 * 3600
    for path in (tmp_path / "elements").glob("satchecker-*.tle"):
        os.utime(path, (old, old))
    elements_for(ten_days_ago, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 2


def test_celestrak_cache_is_reused_then_expires_after_6_hours(tmp_path):
    fake = Fake(celestrak_handler([synthetic_elements(70002)], [synthetic_elements(70001)]))
    elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 2

    sets = elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 2  # served from the cache
    assert {es.source for es in sets} == {"celestrak", "celestrak-supplemental"}

    old = time.time() - 7 * 3600
    for path in (tmp_path / "elements").glob("celestrak-*.tle"):
        os.utime(path, (old, old))
    elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert len(fake.requests) == 4


def test_celestrak_failure_falls_back_to_satchecker(tmp_path):
    def handler(request):
        if request.url.host == "celestrak.org":
            raise httpx.ConnectError("unreachable", request=request)
        return httpx.Response(200, text=satchecker_text([synthetic_elements(70001)]))

    fake = Fake(handler)
    sets = elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert [(es.norad_id, es.source) for es in sets] == [(70001, "satchecker")]
    assert fake.hosts()[-1] == "satchecker.cps.iau.org"


def test_satchecker_http_error_is_a_source_error(tmp_path):
    fake = Fake(lambda request: httpx.Response(500, text="boom"))
    with pytest.raises(SourceError, match="satchecker") as info:
        elements_for(OLD, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert "14 days" in str(info.value)
    assert not (tmp_path / "elements").exists() or not any((tmp_path / "elements").iterdir())


def test_data_dir_follows_the_environment(tmp_path, monkeypatch):
    monkeypatch.setenv("SATLINT_DATA_DIR", str(tmp_path / "data"))
    assert data_dir() == tmp_path / "data"

    body = satchecker_text([synthetic_elements()])
    fake = Fake(lambda request: httpx.Response(200, text=body))
    elements_for(OLD, client=fake.client(), now=NOW)
    assert list((tmp_path / "data" / "elements").glob("satchecker-*.tle"))


def test_data_dir_default(monkeypatch):
    monkeypatch.delenv("SATLINT_DATA_DIR", raising=False)
    assert data_dir() == Path.home() / ".cache" / "satlint"


def test_celestrak_refusal_uses_the_older_copy(tmp_path):
    ok = Fake(celestrak_handler([synthetic_elements(70002)], [synthetic_elements(70001)]))
    elements_for(RECENT, client=ok.client(), now=NOW, cache_dir=tmp_path)
    old = time.time() - 7 * 3600  # past the 6 hour cache, within 3 days
    for path in (tmp_path / "elements").glob("celestrak-*.tle"):
        os.utime(path, (old, old))

    refused = Fake(lambda request: httpx.Response(403, text="Forbidden"))
    sets = elements_for(RECENT, client=refused.client(), now=NOW, cache_dir=tmp_path)
    assert {es.norad_id for es in sets} == {70001, 70002}
    assert len(refused.requests) == 2  # both downloads tried, both refused


def test_celestrak_refusal_without_a_copy_explains_why(tmp_path):
    def handler(request):
        if request.url.host == "celestrak.org":
            return httpx.Response(403, text="Forbidden")
        return httpx.Response(500)

    with pytest.raises(SourceError, match="refuses repeated downloads"):
        elements_for(RECENT, client=Fake(handler).client(), now=NOW, cache_dir=tmp_path)


def _failing_celestrak_and_satchecker(space_track_sets, *, login_ok=True):
    def handler(request):
        host = request.url.host
        if host == "www.space-track.org":
            if request.url.path == "/ajaxauth/login":
                body = '""' if login_ok else '{"Login":"Failed"}'
                return httpx.Response(200, text=body)
            return httpx.Response(200, text=to_tle(space_track_sets))
        return httpx.Response(503)

    return handler


def test_spacetrack_is_the_last_fallback_when_credentials_are_set(tmp_path, monkeypatch):
    monkeypatch.setenv("SPACETRACK_USER", "someone@example.org")
    monkeypatch.setenv("SPACETRACK_PASSWORD", "not-a-real-password")
    fake = Fake(_failing_celestrak_and_satchecker([synthetic_elements(70001)]))

    sets = elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)

    assert [es.source for es in sets] == ["spacetrack"]
    assert fake.hosts()[-2:] == ["www.space-track.org", "www.space-track.org"]
    login = next(r for r in fake.requests if r.url.path == "/ajaxauth/login")
    assert login.method == "POST"
    # Cached: a second call does not log in again.
    count = len(fake.requests)
    elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert "www.space-track.org" not in fake.hosts()[count:]


def test_spacetrack_is_not_used_without_credentials(tmp_path, monkeypatch):
    monkeypatch.delenv("SPACETRACK_USER", raising=False)
    monkeypatch.delenv("SPACETRACK_PASSWORD", raising=False)
    fake = Fake(_failing_celestrak_and_satchecker([synthetic_elements(70001)]))

    with pytest.raises(SourceError):
        elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert "www.space-track.org" not in fake.hosts()


def test_spacetrack_refused_login_is_explained_without_the_password(tmp_path, monkeypatch):
    monkeypatch.setenv("SPACETRACK_USER", "someone@example.org")
    monkeypatch.setenv("SPACETRACK_PASSWORD", "not-a-real-password")
    fake = Fake(_failing_celestrak_and_satchecker([], login_ok=False))

    with pytest.raises(SourceError, match="login refused") as info:
        elements_for(RECENT, client=fake.client(), now=NOW, cache_dir=tmp_path)
    assert "not-a-real-password" not in str(info.value)


@pytest.fixture(autouse=True)
def no_retry_wait(monkeypatch):
    monkeypatch.setattr("satlint.sources.RETRY_WAIT_SECONDS", 0.0)


def test_a_timeout_is_retried_once(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            raise httpx.ReadTimeout("slow", request=request)
        return httpx.Response(200, text=satchecker_text([synthetic_elements(70001)]))

    sets = elements_for(OLD, client=Fake(handler).client(), now=NOW, cache_dir=tmp_path)
    assert len(calls) == 2
    assert [es.norad_id for es in sets] == [70001]


@pytest.mark.parametrize("status", [502, 503, 504])
def test_a_gateway_error_is_retried_once(tmp_path, status):
    calls = []

    def handler(request):
        calls.append(request)
        if len(calls) == 1:
            return httpx.Response(status, text="Bad Gateway")
        return httpx.Response(200, text=satchecker_text([synthetic_elements(70001)]))

    sets = elements_for(OLD, client=Fake(handler).client(), now=NOW, cache_dir=tmp_path)
    assert len(calls) == 2
    assert [es.norad_id for es in sets] == [70001]


def test_a_lasting_gateway_error_is_reported(tmp_path):
    calls = []

    def handler(request):
        calls.append(request)
        return httpx.Response(502, text="Bad Gateway")

    with pytest.raises(SourceError, match="502"):
        elements_for(OLD, client=Fake(handler).client(), now=NOW, cache_dir=tmp_path)
    assert len(calls) == 2
