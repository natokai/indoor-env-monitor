"""indoor_correction（測定値の補正。FR-0063）の読み書き。"""

from __future__ import annotations

from dataclasses import asdict
from typing import Final
from zoneinfo import ZoneInfo

from sqlalchemy.dialects.sqlite import insert

from co2_monitor.database import Database
from co2_monitor.models import IndoorCorrection
from co2_monitor.repositories.corrected_readings import load_correction
from co2_monitor.repositories.indoor_daily_stats import rebuild_all
from co2_monitor.schema import indoor_correction

_CORRECTION_ID: Final = 1


class IndoorCorrectionRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def get(self) -> IndoorCorrection:
        async with self._database.read() as conn:
            return await load_correction(conn)

    async def save(self, correction: IndoorCorrection) -> None:
        """補正を保存し、日ごとの集計を同じトランザクションで作り直す（変わらなければ何もしない）。"""
        row = asdict(correction)
        async with self._database.write() as conn:
            if await load_correction(conn) == correction:
                return
            await conn.execute(
                insert(indoor_correction)
                .values(id=_CORRECTION_ID, **row)
                .on_conflict_do_update(index_elements=[indoor_correction.c.id], set_=row)
            )
            await rebuild_all(conn, self._zone)
