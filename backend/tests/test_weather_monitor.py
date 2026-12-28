"""天気の地域と取得元の変更（FR-0032）のテスト。取得元は偽物、DB は一時フォルダの SQLite を使う。"""

from __future__ import annotations

import asyncio
import datetime as dt
from collections.abc import AsyncIterator, Callable
from zoneinfo import ZoneInfo

import httpx
import pytest
from sqlalchemy.exc import OperationalError

from co2_monitor.database import Database
from co2_monitor.integrations.weather_client import (
    ObservationHistory,
    WeatherClient,
    WeatherFetchError,
)
from co2_monitor.integrations.weather_sources import HttpWeatherSources
from co2_monitor.models import (
    GeoPoint,
    MapLocation,
    WeatherCurrent,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSnapshot,
    WeatherSource,
)
from co2_monitor.repositories import WeatherRepository
from co2_monitor.services.weather_monitor import WeatherMonitor
from tests.factories import TOKYO_JMA, TOKYO_POINT

FUKUOKA_POINT = GeoPoint(33.59, 130.401)
LINKS = {"tokyo": TOKYO_POINT, "fukuoka": FUKUOKA_POINT}
TOKYO = WeatherPlace(TOKYO_POINT, TOKYO_JMA, "tokyo", "見本の市")
FUKUOKA = WeatherPlace(FUKUOKA_POINT, None, "fukuoka", "見本の市")
TS = dt.datetime(2026, 11, 3, 3, 0, tzinfo=dt.UTC)


class FakeClient:
    def __init__(self, sources: FakeSources, place: WeatherPlace) -> None:
        self._sources = sources
        self._place = place

    async def fetch(self) -> WeatherSnapshot:
        self._sources.fetched.append(self._place)
        if self._sources.error is not None:
            raise self._sources.error
        current = WeatherCurrent(TS, self._place.source, 10.0, 60.0, 1, fetched_at=TS)
        return WeatherSnapshot(current=current, daily=())


class FakeSources:
    def __init__(self) -> None:
        self.error: Exception | None = None
        self.fetched: list[WeatherPlace] = []
        self.located: list[MapLocation] = []

    async def read_link(self, url: str) -> MapLocation:
        if url not in LINKS:
            raise WeatherPlaceError(WeatherPlaceErrorCode.UNSUPPORTED_LINK)
        return MapLocation(LINKS[url], url, None)

    async def locate(self, source: WeatherSource, location: MapLocation) -> WeatherPlace:
        self.located.append(location)
        jma = TOKYO_JMA if source is WeatherSource.JMA else None
        return WeatherPlace(location.point, jma, location.url, "見本の市")

    def connect(self, place: WeatherPlace) -> tuple[WeatherClient, ObservationHistory | None]:
        return FakeClient(self, place), None


type StartMonitor = Callable[[WeatherRepository], WeatherMonitor]


@pytest.fixture
def sources() -> FakeSources:
    return FakeSources()


@pytest.fixture
def repository(database: Database) -> WeatherRepository:
    return WeatherRepository(database)


@pytest.fixture
async def new_monitor(sources: FakeSources) -> AsyncIterator[StartMonitor]:
    created: list[WeatherMonitor] = []

    def create(repository: WeatherRepository) -> WeatherMonitor:
        monitor = WeatherMonitor(
            sources,
            repository,
            zone=ZoneInfo("Asia/Tokyo"),
            interval_s=3600,
            backfill_window=dt.timedelta(days=7),
        )
        created.append(monitor)
        return monitor

    yield create
    for monitor in created:
        await monitor.stop()


async def wait_until(condition: Callable[[], bool]) -> None:
    for _ in range(500):
        if condition():
            return
        await asyncio.sleep(0.01)
    pytest.fail("the condition was not met in time")


async def test_does_not_fetch_until_a_place_is_set(
    new_monitor: StartMonitor, repository: WeatherRepository, sources: FakeSources
) -> None:
    monitor = new_monitor(repository)
    await monitor.start()
    await asyncio.sleep(0.05)

    assert monitor.place is None
    assert sources.fetched == []


async def test_saves_the_place_and_shows_its_weather_at_once(
    new_monitor: StartMonitor, repository: WeatherRepository, sources: FakeSources
) -> None:
    monitor = new_monitor(repository)
    await monitor.start()

    assert await monitor.change(WeatherSource.JMA, "tokyo") == TOKYO

    assert monitor.place == TOKYO
    assert await repository.get_place() == TOKYO
    assert await repository.get_latest_current() is not None
    # 確かめる1回のあと、定期取得が動き始める
    await wait_until(lambda: len(sources.fetched) == 2)


async def test_continues_with_the_saved_place_after_a_restart(
    new_monitor: StartMonitor, repository: WeatherRepository, sources: FakeSources
) -> None:
    first = new_monitor(repository)
    await first.start()
    await first.change(WeatherSource.OPEN_METEO, "fukuoka")
    await first.stop()
    sources.fetched.clear()

    second = new_monitor(repository)
    await second.start()

    assert second.place == FUKUOKA
    await wait_until(lambda: sources.fetched == [FUKUOKA])


async def test_changes_only_the_source_without_a_link(
    new_monitor: StartMonitor, repository: WeatherRepository, sources: FakeSources
) -> None:
    monitor = new_monitor(repository)
    await monitor.start()
    await monitor.change(WeatherSource.JMA, "tokyo")

    place = await monitor.change(WeatherSource.OPEN_METEO, None)

    # 前に貼ったリンクと、分かっている名前を引き継ぐ
    assert place == WeatherPlace(TOKYO_POINT, None, "tokyo", "見本の市")
    assert sources.located[-1] == MapLocation(TOKYO_POINT, "tokyo", "見本の市")
    assert await repository.get_place() == place


async def test_the_first_setting_needs_a_link(
    new_monitor: StartMonitor, repository: WeatherRepository
) -> None:
    monitor = new_monitor(repository)
    await monitor.start()

    with pytest.raises(WeatherPlaceError) as excinfo:
        await monitor.change(WeatherSource.JMA, None)
    assert excinfo.value.code is WeatherPlaceErrorCode.LINK_REQUIRED


@pytest.mark.parametrize("error", [httpx.ConnectError("offline"), WeatherFetchError("broken")])
async def test_keeps_the_previous_place_when_the_new_one_cannot_be_fetched(
    new_monitor: StartMonitor,
    repository: WeatherRepository,
    sources: FakeSources,
    error: Exception,
) -> None:
    monitor = new_monitor(repository)
    await monitor.start()
    await monitor.change(WeatherSource.JMA, "tokyo")
    sources.error = error

    with pytest.raises(WeatherPlaceError) as excinfo:
        await monitor.change(WeatherSource.OPEN_METEO, "fukuoka")

    assert excinfo.value.code is WeatherPlaceErrorCode.UNAVAILABLE
    assert monitor.place == TOKYO
    assert await repository.get_place() == TOKYO


@pytest.mark.parametrize(
    "link", ["https://maps.app.goo.gl/AbC123", "https://www.google.com/maps/@35.681,139.767,15z"]
)
async def test_a_failed_change_does_not_log_the_location(
    repository: WeatherRepository, caplog: pytest.LogCaptureFixture, link: str
) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        monitor = WeatherMonitor(
            HttpWeatherSources(http, time_zone="Asia/Tokyo"),
            repository,
            zone=ZoneInfo("Asia/Tokyo"),
            interval_s=3600,
            backfill_window=dt.timedelta(days=7),
        )
        with pytest.raises(WeatherPlaceError):
            await monitor.change(WeatherSource.OPEN_METEO, link)

    assert "HTTPStatusError (HTTP 503)" in caplog.text
    for secret in ("https://", "AbC123", "35.681", "139.767"):
        assert secret not in caplog.text


async def test_keeps_fetching_the_previous_place_when_saving_fails(
    new_monitor: StartMonitor, database: Database, sources: FakeSources
) -> None:
    class FullDisk(WeatherRepository):
        full = False

        async def replace_place(
            self, place: WeatherPlace, snapshot: WeatherSnapshot, today: dt.date
        ) -> None:
            if self.full:
                raise OperationalError("insert", {}, Exception("disk is full"))
            await super().replace_place(place, snapshot, today)

    repository = FullDisk(database)
    monitor = new_monitor(repository)
    await monitor.start()
    await monitor.change(WeatherSource.JMA, "tokyo")
    await wait_until(lambda: len(sources.fetched) == 2)
    repository.full = True
    sources.fetched.clear()

    with pytest.raises(OperationalError):
        await monitor.change(WeatherSource.JMA, "fukuoka")

    assert monitor.place == TOKYO
    await wait_until(lambda: sources.fetched[-1:] == [TOKYO])
