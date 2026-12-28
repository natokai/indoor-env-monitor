"""import_interval（端末から自動で取り込む間隔。FR-0067）の読み書き。"""

from __future__ import annotations

from typing import Final

from sqlalchemy import select
from sqlalchemy.dialects.sqlite import insert

from co2_monitor.database import Database
from co2_monitor.models import DEFAULT_IMPORT_INTERVAL_MIN
from co2_monitor.schema import import_interval

_INTERVAL_ID: Final = 1


class ImportIntervalRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def get(self) -> int:
        """間隔[分]。まだ設定していなければ既定の値。"""
        async with self._database.read() as conn:
            saved = await conn.scalar(select(import_interval.c.interval_min))
        return DEFAULT_IMPORT_INTERVAL_MIN if saved is None else saved

    async def save(self, interval_min: int) -> None:
        async with self._database.write() as conn:
            await conn.execute(
                insert(import_interval)
                .values(id=_INTERVAL_ID, interval_min=interval_min)
                .on_conflict_do_update(
                    index_elements=[import_interval.c.id], set_={"interval_min": interval_min}
                )
            )
