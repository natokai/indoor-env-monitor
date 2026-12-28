"""天気の地域と取得元の設定（FR-0031）を持ち、設定に合わせて定期取得（FR-0027）を動かす。"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from typing import Protocol
from zoneinfo import ZoneInfo

import httpx

from co2_monitor.integrations.weather_client import (
    ObservationHistory,
    WeatherClient,
    WeatherFetchError,
    describe_error,
)
from co2_monitor.models import (
    MapLocation,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSnapshot,
    WeatherSource,
)
from co2_monitor.services.weather_poller import WeatherPoller, WeatherStore

logger = logging.getLogger(__name__)


class WeatherSources(Protocol):
    """地域の決定と、取得元への接続（integrations.weather_sources.HttpWeatherSources）。"""

    async def read_link(self, url: str) -> MapLocation: ...

    async def locate(self, source: WeatherSource, location: MapLocation) -> WeatherPlace: ...

    def connect(self, place: WeatherPlace) -> tuple[WeatherClient, ObservationHistory | None]: ...


class WeatherPlaceStore(WeatherStore, Protocol):
    """天気と、その地域の保存先（repositories.WeatherRepository）。"""

    async def get_place(self) -> WeatherPlace | None: ...

    async def replace_place(
        self, place: WeatherPlace, snapshot: WeatherSnapshot, today: dt.date
    ) -> None: ...


class WeatherMonitor:
    def __init__(
        self,
        sources: WeatherSources,
        repository: WeatherPlaceStore,
        *,
        zone: ZoneInfo,
        interval_s: float,
        backfill_window: dt.timedelta,
    ) -> None:
        self._sources = sources
        self._repository = repository
        self._zone = zone
        self._interval_s = interval_s
        self._backfill_window = backfill_window
        self._place: WeatherPlace | None = None
        self._polling: asyncio.Task[None] | None = None
        # 変更を1つずつ行う
        self._changing = asyncio.Lock()

    @property
    def place(self) -> WeatherPlace | None:
        """いまの設定。まだ設定していなければ None（天気は取得しない）。"""
        return self._place

    async def start(self) -> None:
        """保存してある設定で、定期取得を始める。"""
        self._place = await self._repository.get_place()
        self._start_polling()

    async def stop(self) -> None:
        if self._polling is not None:
            self._polling.cancel()
            await asyncio.gather(self._polling, return_exceptions=True)
            self._polling = None

    async def change(self, source: WeatherSource, map_url: str | None) -> WeatherPlace:
        """地域と取得元を変える。map_url がなければ、地域は変えずに取得元だけを変える。

        新しい設定で天気を1回取得できたときだけ保存する。できなければ、前の設定のまま続ける。

        Raises:
            WeatherPlaceError: 地域を決められない、または天気を取得できない
            sqlalchemy.exc.SQLAlchemyError: 保存できない
        """
        async with self._changing:
            try:
                location = await self._resolve_location(map_url)
                place = await self._sources.locate(source, location)
                client, _ = self._sources.connect(place)
                snapshot = await client.fetch()
            except (httpx.HTTPError, WeatherFetchError) as exc:
                logger.warning("Failed to change the weather place: %s", describe_error(exc))
                raise WeatherPlaceError(WeatherPlaceErrorCode.UNAVAILABLE) from exc

            # 前の地域の取得が、入れ替えたあとに保存されないように、先に止める
            await self.stop()
            try:
                if place != self._place:
                    today = dt.datetime.now(self._zone).date()
                    await self._repository.replace_place(place, snapshot, today)
                    self._place = place
                    logger.info("Weather place changed (source: %s)", place.source)
            finally:
                self._start_polling()
            return place

    async def _resolve_location(self, map_url: str | None) -> MapLocation:
        if map_url is not None:
            return await self._sources.read_link(map_url)
        if self._place is None:
            raise WeatherPlaceError(WeatherPlaceErrorCode.LINK_REQUIRED)
        return MapLocation(self._place.point, self._place.map_url, self._place.name)

    def _start_polling(self) -> None:
        if self._place is None:
            return
        client, history = self._sources.connect(self._place)
        poller = WeatherPoller(
            client,
            self._repository,
            interval_s=self._interval_s,
            history=history,
            backfill_window=self._backfill_window,
        )
        self._polling = asyncio.create_task(poller.run_forever(), name="weather-poller")
