"""天気の定期取得と、観測の抜けのさかのぼり（FR-0030）のテスト。取得元と DB は偽物に差し替える。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

import httpx
import pytest
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.integrations.open_meteo import OpenMeteoClient
from co2_monitor.models import OutdoorReading, WeatherCurrent, WeatherSnapshot, WeatherSource
from co2_monitor.services.weather_poller import WeatherPoller

JST = dt.timezone(dt.timedelta(hours=9))
INTERVAL = dt.timedelta(minutes=10)
WINDOW = dt.timedelta(days=7)


def jst(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=JST)


def snapshot(ts: dt.datetime) -> WeatherSnapshot:
    current = WeatherCurrent(
        ts=ts,
        source=WeatherSource.JMA,
        temperature_c=10.0,
        humidity_pct=60.0,
        weather_code=100,
        fetched_at=ts,
    )
    return WeatherSnapshot(current=current, daily=())


class FakeClient:
    def __init__(self, *observed: dt.datetime) -> None:
        self._observed = list(observed)

    async def fetch(self) -> WeatherSnapshot:
        return snapshot(self._observed.pop(0))


class FakeHistory:
    def __init__(self, error: Exception | None = None) -> None:
        self.calls: list[tuple[dt.datetime, dt.datetime]] = []
        self._error = error

    @property
    def source(self) -> WeatherSource:
        return WeatherSource.JMA

    @property
    def observation_interval(self) -> dt.timedelta:
        return INTERVAL

    async def fetch_observations(
        self, after: dt.datetime, before: dt.datetime
    ) -> list[OutdoorReading]:
        self.calls.append((after, before))
        if self._error is not None:
            raise self._error
        return [OutdoorReading(ts=after + INTERVAL, temperature_c=9.0, humidity_pct=70.0)]


class FakeStore:
    def __init__(self, gaps: list[tuple[dt.datetime, dt.datetime]]) -> None:
        self.gaps = gaps
        self.saved: list[WeatherSnapshot] = []
        self.added: list[OutdoorReading] = []
        self.gap_queries: list[tuple[dt.datetime, dt.datetime, dt.timedelta]] = []

    async def save_snapshot(self, snapshot: WeatherSnapshot) -> None:
        self.saved.append(snapshot)

    async def add_observations(
        self,
        source: WeatherSource,
        readings: Sequence[OutdoorReading],
        fetched_at: dt.datetime,
    ) -> int:
        assert source is WeatherSource.JMA
        self.added.extend(readings)
        return len(readings)

    async def list_observation_gaps(
        self, start: dt.datetime, end: dt.datetime, interval: dt.timedelta
    ) -> list[tuple[dt.datetime, dt.datetime]]:
        self.gap_queries.append((start, end, interval))
        return [(a, b) for a, b in self.gaps if start <= a and b <= end]


def poller(client: FakeClient, store: FakeStore, history: FakeHistory | None) -> WeatherPoller:
    return WeatherPoller(client, store, interval_s=600, history=history, backfill_window=WINDOW)


OLD_GAP = (jst(27, 0, 30), jst(27, 22, 10))
NEW_GAP = (jst(28, 0, 30), jst(28, 13, 50))


async def test_first_fetch_fills_every_gap_of_the_window_newest_first() -> None:
    store = FakeStore([OLD_GAP, NEW_GAP])
    history = FakeHistory()

    assert await poller(FakeClient(jst(28, 14, 0)), store, history).fetch_once()

    assert store.gap_queries == [(jst(28, 14, 0) - WINDOW, jst(28, 14, 0), INTERVAL)]
    assert history.calls == [NEW_GAP, OLD_GAP]
    assert [r.ts for r in store.added] == [jst(28, 0, 40), jst(27, 0, 40)]


async def test_later_fetches_only_check_after_the_previous_observation() -> None:
    store = FakeStore([OLD_GAP])
    history = FakeHistory()
    weather = poller(FakeClient(jst(28, 14, 0), jst(28, 14, 30)), store, history)
    await weather.fetch_once()
    # 前回の観測のあとに抜け（取得に失敗した周期）ができた。古い抜けは問い合わせ直さない
    store.gaps.append((jst(28, 14, 0), jst(28, 14, 30)))

    await weather.fetch_once()

    assert store.gap_queries[1] == (jst(28, 14, 0), jst(28, 14, 30), INTERVAL)
    assert history.calls == [OLD_GAP, (jst(28, 14, 0), jst(28, 14, 30))]


async def test_a_failed_backfill_is_retried_from_the_same_start() -> None:
    store = FakeStore([NEW_GAP])
    history = FakeHistory(error=httpx.ConnectError("offline"))
    weather = poller(FakeClient(jst(28, 14, 0), jst(28, 14, 10)), store, history)

    # 最新の取得は成功しているので True（抜けは次の周期でやり直す）
    assert await weather.fetch_once()
    await weather.fetch_once()

    assert store.gap_queries[1][0] == jst(28, 14, 10) - WINDOW
    assert history.calls == [NEW_GAP, NEW_GAP]
    assert store.added == []


def _server_error() -> httpx.HTTPStatusError:
    url = "https://www.jma.go.jp/bosai/amedas/data/point/44132/20261128_12.json"
    request = httpx.Request("GET", url)
    return httpx.HTTPStatusError(
        f"Server error '503' for url '{url}'",
        request=request,
        response=httpx.Response(503, request=request),
    )


async def test_failed_requests_do_not_log_the_location(caplog: pytest.LogCaptureFixture) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = OpenMeteoClient(http, latitude=35.681, longitude=139.767, time_zone="Asia/Tokyo")
        weather = WeatherPoller(
            client, FakeStore([]), interval_s=600, history=None, backfill_window=WINDOW
        )
        assert not await weather.fetch_once()

    history = FakeHistory(error=_server_error())
    assert await poller(FakeClient(jst(28, 14, 0)), FakeStore([NEW_GAP]), history).fetch_once()

    assert caplog.text.count("HTTPStatusError (HTTP 503)") == 2
    for secret in ("https://", "35.681", "139.767", "44132"):
        assert secret not in caplog.text


async def test_a_database_error_during_backfill_is_retried(
    caplog: pytest.LogCaptureFixture,
) -> None:
    class BrokenStore(FakeStore):
        async def list_observation_gaps(
            self, start: dt.datetime, end: dt.datetime, interval: dt.timedelta
        ) -> list[tuple[dt.datetime, dt.datetime]]:
            self.gap_queries.append((start, end, interval))
            raise SQLAlchemyError("database is locked")

    store = BrokenStore([])
    weather = poller(FakeClient(jst(28, 14, 0), jst(28, 14, 10)), store, FakeHistory())

    assert await weather.fetch_once()
    await weather.fetch_once()

    assert store.gap_queries[1][0] == jst(28, 14, 10) - WINDOW
    assert "database is locked" in caplog.text


async def test_without_history_the_gaps_are_left_as_they_are() -> None:
    # Open-Meteo は過去の観測を取得しない（DSN-0070）
    store = FakeStore([NEW_GAP])

    assert await poller(FakeClient(jst(28, 14, 0)), store, None).fetch_once()

    assert len(store.saved) == 1
    assert store.gap_queries == []
    assert store.added == []
