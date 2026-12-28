"""見本モード（FR-0070）の DB に、計算で作った値をまとめて入れる。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import dataclass, fields
from zoneinfo import ZoneInfo

from sqlalchemy import Table
from sqlalchemy.dialects.sqlite import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.database import Database
from co2_monitor.models import (
    ConditionEntry,
    DeviceImportLog,
    IndoorReading,
    WeatherCurrent,
    WeatherDaily,
)
from co2_monitor.repositories.indoor_daily_stats import refresh_days
from co2_monitor.schema import (
    daily_conditions,
    device_imports,
    indoor_readings,
    weather_current,
    weather_daily,
)


@dataclass(frozen=True, slots=True)
class SampleRows:
    readings: Sequence[IndoorReading]
    weather: Sequence[WeatherCurrent]
    forecasts: Sequence[WeatherDaily]
    imports: Sequence[DeviceImportLog]
    conditions: Sequence[ConditionEntry] = ()


class SampleRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def add(self, rows: SampleRows, *, refresh_stats: bool) -> None:
        """rows を入れる。すでにある行（見ている人が変えたものを含む）は変えない。

        refresh_stats：その日の集計も作り直すか（あとで全部を作るなら、要らない）。
        """
        now = dt.datetime.now(dt.UTC)
        async with self._database.write() as conn:
            await _insert(conn, indoor_readings, rows.readings)
            await _insert(conn, weather_current, rows.weather)
            await _insert(conn, weather_daily, rows.forecasts)
            await _insert(conn, device_imports, rows.imports)
            await _insert(conn, daily_conditions, rows.conditions, updated_at=now)
            if refresh_stats:
                days = {reading.ts.astimezone(self._zone).date() for reading in rows.readings}
                await refresh_days(conn, days, self._zone)


type _Row = IndoorReading | WeatherCurrent | WeatherDaily | DeviceImportLog | ConditionEntry


async def _insert(
    conn: AsyncConnection, table: Table, rows: Sequence[_Row], **extra: dt.datetime
) -> None:
    if rows:
        names = [field.name for field in fields(rows[0])]
        values = [{name: getattr(row, name) for name in names} | extra for row in rows]
        await conn.execute(insert(table).on_conflict_do_nothing(), values)
