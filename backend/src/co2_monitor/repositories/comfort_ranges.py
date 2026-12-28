"""comfort_ranges（基準値の設定。FR-0065）の読み書き。"""

from __future__ import annotations

from dataclasses import asdict
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.sqlite import insert

from co2_monitor.database import Database
from co2_monitor.models import ComfortRanges
from co2_monitor.repositories.indoor_aggregates import load_comfort_ranges
from co2_monitor.repositories.indoor_daily_stats import rebuild_all
from co2_monitor.schema import comfort_ranges

_RANGES_ID: Final = 1


class ComfortRangesRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def get(self) -> ComfortRanges:
        async with self._database.read() as conn:
            return await load_comfort_ranges(conn)

    async def save(self, ranges: ComfortRanges) -> None:
        """基準値を保存し、日ごとの集計を同じトランザクションで作り直す（変わらなければ何もしない）。"""
        row = asdict(ranges)
        async with self._database.write() as conn:
            if await load_comfort_ranges(conn) == ranges:
                return
            await conn.execute(
                insert(comfort_ranges)
                .values(id=_RANGES_ID, **row)
                .on_conflict_do_update(index_elements=[comfort_ranges.c.id], set_=row)
            )
            await rebuild_all(conn, self._zone)
