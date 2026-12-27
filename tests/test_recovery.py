import json
from datetime import datetime, timedelta

import pytest
import requests

from kl_stadium_calendar import fetch, pipeline
from kl_stadium_calendar.fetch import Fetcher
from kl_stadium_calendar.models import FetchResult
from kl_stadium_calendar.normalize import MALAYSIA_TZ

NOW = datetime(2026, 12, 27, 7, 0, tzinfo=MALAYSIA_TZ)
URL = "https://source.test/events"


def response(status, headers=None):
    result = requests.Response()
    result.status_code = status
    result.url = URL
    result._content = b"{}"
    result.headers.update({"content-type": "application/json", **(headers or {})})
    return result


@pytest.fixture
def web(monkeypatch):
    """Scripted responses for requests.request, recording calls and sleeps."""

    class Web:
        script, calls, sleeps = [], 0, []

    web = Web()
    web.sleeps = []

    def request(method, url, **kwargs):
        web.calls += 1
        item = web.script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    monkeypatch.setattr(fetch.requests, "request", request)
    monkeypatch.setattr(fetch.time, "sleep", web.sleeps.append)
    return web


def test_retries_temporary_failures(web):
    web.script = [response(503), requests.ConnectionError(), response(200)]

    assert Fetcher().get(URL).status_code == 200
    assert web.sleeps == [3.0, 10.0]


def test_gives_up_after_last_retry(web):
    web.script = [response(503)] * 3

    with pytest.raises(requests.HTTPError, match="503"):
        Fetcher().post_json(URL, {})
    assert web.calls == 3


@pytest.mark.parametrize("status", [403, 404, 405])
def test_does_not_retry_refusals(web, status):
    web.script = [response(status)]

    with pytest.raises(requests.HTTPError, match=str(status)):
        Fetcher().get(URL)
    assert web.calls == 1 and web.sleeps == []


def test_honours_retry_after_but_not_long_waits(web):
    web.script = [response(429, {"retry-after": "20"}), response(200)]
    Fetcher().get(URL)
    assert web.sleeps == [20.0]

    web.script = [response(429, {"retry-after": "3600"})]
    with pytest.raises(requests.HTTPError, match="429"):
        Fetcher().get(URL)
    assert web.sleeps == [20.0]


@pytest.fixture
def run(tmp_path, monkeypatch):
    """Run the pipeline on one source; `titles` None means the fetch is refused."""
    (tmp_path / "manual.json").write_text("[]")
    state = {}

    class FakeFetcher:
        def get(self, url):
            if state["titles"] is None:
                raise requests.HTTPError("403 Client Error")
            events = [
                {"title": title, "start_date": "2027-02-06 18:30:00", "venue": {"venue": "Unifi Arena"}}
                for title in state["titles"]
            ]
            return FetchResult(url, url, 200, "application/json", json.dumps({"events": events}))

    monkeypatch.setattr(pipeline, "Fetcher", FakeFetcher)

    def go(titles, day=0, url=URL, min_events=0):
        state["titles"] = titles
        config = [{"id": "kl", "name": "KL", "url": url, "min_events": min_events}]
        (tmp_path / "sources.json").write_text(json.dumps(config))
        out = tmp_path / "public"
        pipeline.run_pipeline(
            tmp_path / "sources.json",
            out,
            now=NOW + timedelta(days=day),
            manual_events_path=tmp_path / "manual.json",
            last_good_path=tmp_path / "state" / "last_good.json",
        )
        events = json.loads((out / "events.json").read_text())
        return [event["title"] for event in events], json.loads((out / "health.json").read_text())

    go.state_file = tmp_path / "state" / "last_good.json"
    return go


def test_failed_source_reuses_last_good_events_and_stays_reported(run):
    assert run(["RAAJA 50"])[0] == ["RAAJA 50"]

    titles, health = run(None, day=1)

    assert titles == ["RAAJA 50"]
    assert health["failed_sources"] == ["kl"]
    assert health["recovered_sources"] == ["kl"]


def test_last_good_events_expire_and_are_not_renewed_by_reuse(run):
    run(["RAAJA 50"])
    assert run(None, day=6)[0] == ["RAAJA 50"]
    assert run(None, day=8)[0] == []


def test_recovered_source_replaces_last_good_events(run):
    run(["Old Show"])
    run(None, day=1)
    assert run(["New Show"], day=2)[0] == ["New Show"]
    assert run(None, day=3)[0] == ["New Show"]


def test_empty_result_is_trusted_unless_below_min_events(run):
    run(["RAAJA 50"], min_events=1)

    titles, health = run([], day=1, min_events=1)
    assert titles == ["RAAJA 50"]
    assert len(health["alerts"]) == 1

    assert run([], day=2)[0] == []
    assert run(None, day=3)[0] == []


def test_ignores_events_saved_for_another_url_or_corrupt_state(run):
    run(["RAAJA 50"])
    assert run(None, day=1, url="https://source.test/other")[0] == []

    run.state_file.write_text("{not json")
    assert run(None, day=1)[0] == []
    run.state_file.write_text('{"kl": {"url": 1}}')
    assert run(None, day=1)[0] == []
