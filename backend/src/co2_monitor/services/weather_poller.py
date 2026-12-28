"""外の天気を、設定で選んだ1つの取得元から、起動時と一定間隔で取得して保存する（FR-0027）。

取得元が過去の観測を返せるとき（気象庁）は、止まっていた間などの観測の抜けもさかのぼって埋める。
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import Sequence
from typing import Protocol

import httpx
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.integrations.weather_client import (
    ObservationHistory,
    WeatherClient,
    WeatherFetchError,
    describe_error,
)
from co2_monitor.models import OutdoorReading, WeatherSnapshot, WeatherSource

logger = logging.getLogger(__name__)


class WeatherStore(Protocol):
    """天気の保存先（repositories.WeatherRepository）。"""

    async def save_snapshot(self, snapshot: WeatherSnapshot) -> None: ...

    async def add_observations(
        self,
        source: WeatherSource,
        readings: Sequence[OutdoorReading],
        fetched_at: dt.datetime,
    ) -> int: ...

    async def list_observation_gaps(
        self, start: dt.datetime, end: dt.datetime, interval: dt.timedelta
    ) -> list[tuple[dt.datetime, dt.datetime]]: ...


class WeatherPoller:
    def __init__(
        self,
        client: WeatherClient,
        repository: WeatherStore,
        *,
        interval_s: float,
        history: ObservationHistory | None,
        backfill_window: dt.timedelta,
    ) -> None:
        self._client = client
        self._repository = repository
        self._interval_s = interval_s
        self._history = history
        self._backfill_window = backfill_window
        # ここまでの抜けは確かめ終えた（取得元に残っていない抜けを周期ごとに問い合わせ直さない）。
        # プロセスの中だけで持つので、起動し直したら範囲の全体をもう一度確かめる
        self._backfilled_until: dt.datetime | None = None

    async def run_forever(self) -> None:
        """すぐに1回取得し、その後 interval_s ごとに取得する。失敗したら次の周期で再取得する。"""
        while True:
            await self.fetch_once()
            await asyncio.sleep(self._interval_s)

    async def fetch_once(self) -> bool:
        """1回取得して保存し、観測の抜けを埋める。最新の取得・保存に成功したら True。"""
        try:
            snapshot = await self._client.fetch()
            await self._repository.save_snapshot(snapshot)
        except (httpx.HTTPError, WeatherFetchError, SQLAlchemyError) as exc:
            logger.warning("Failed to fetch or save weather: %s", describe_error(exc))
            return False

        current = snapshot.current
        logger.info(
            "Fetched weather from %s: observed at %s, %s°C, %s%%, %d forecast day(s)",
            current.source,
            current.ts.isoformat(),
            current.temperature_c,
            current.humidity_pct,
            len(snapshot.daily),
        )
        if self._history is not None:
            await self._backfill(self._history, until=current.ts)
        return True

    async def _backfill(self, history: ObservationHistory, *, until: dt.datetime) -> None:
        """until（保存した最新の観測）までの抜けを、新しい抜けから順に埋める。

        途中で失敗したら、確かめ終えた時刻を進めずに次の周期でやり直す。
        """
        start = until - self._backfill_window
        if self._backfilled_until is not None:
            start = max(start, self._backfilled_until)
        try:
            gaps = await self._repository.list_observation_gaps(
                start, until, history.observation_interval
            )
            added = 0
            for after, before in reversed(gaps):
                readings = await history.fetch_observations(after, before)
                added += await self._repository.add_observations(
                    history.source, readings, dt.datetime.now(dt.UTC)
                )
        except (httpx.HTTPError, WeatherFetchError, SQLAlchemyError) as exc:
            logger.warning("Failed to backfill weather observations: %s", describe_error(exc))
            return

        self._backfilled_until = until
        if gaps:
            logger.info(
                "Backfilled %d weather observation(s) in %d gap(s) since %s",
                added,
                len(gaps),
                start.isoformat(),
            )
