"""device_key（端末の API の鍵。FR-0009）の読み書き。"""

from __future__ import annotations

import datetime as dt
from typing import Final

from sqlalchemy import select, update
from sqlalchemy.dialects.sqlite import insert

from co2_monitor.database import Database
from co2_monitor.schema import device_key

_KEY_ID: Final = 1


class DeviceKeyRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def get_paired(self) -> str | None:
        """端末に設定できた鍵。まだなければ None。"""
        query = select(device_key.c.api_key).where(device_key.c.paired_at.is_not(None))
        async with self._database.read() as conn:
            return await conn.scalar(query)

    async def get_or_add(self, new_key: str) -> str:
        """保存してある鍵。なければ new_key を保存して返す。"""
        async with self._database.write() as conn:
            await conn.execute(
                insert(device_key).values(id=_KEY_ID, api_key=new_key).on_conflict_do_nothing()
            )
            saved: str = (await conn.execute(select(device_key.c.api_key))).scalar_one()
        return saved

    async def mark_paired(self, at: dt.datetime) -> None:
        async with self._database.write() as conn:
            await conn.execute(update(device_key).values(paired_at=at))
