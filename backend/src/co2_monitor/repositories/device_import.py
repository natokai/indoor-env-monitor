"""端末の記録の取り込み（indoor_readings・device_boots・device_import_state・device_imports）。

取り込んだ日の日ごとの集計（indoor_daily_stats）も、同じトランザクションの中で計算し直す。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Collection, Sequence
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import Select, not_, or_, select
from sqlalchemy.dialects.sqlite import Insert, insert

from co2_monitor.database import Database
from co2_monitor.models import (
    BootAnchor,
    DeviceImportLog,
    ImportOutcome,
    IndoorReading,
)
from co2_monitor.repositories.indoor_daily_stats import refresh_days
from co2_monitor.schema import (
    device_boots,
    device_import_state,
    device_imports,
    indoor_readings,
)


def _upsert_anchor() -> Insert:
    """起動の開始時刻を保存する。正確な開始時刻を、推定で上書きしない。"""
    statement = insert(device_boots)
    new = statement.excluded
    return statement.on_conflict_do_update(
        index_elements=[device_boots.c.log_uid, device_boots.c.boot],
        set_={"start_ts": new.start_ts, "exact": new.exact},
        where=or_(new.exact, not_(device_boots.c.exact)),
    )


def _upsert_cursor(log_uid: int, next_id: int) -> Insert:
    position = {"next_id": next_id, "updated_at": dt.datetime.now(dt.UTC)}
    return (
        insert(device_import_state)
        .values(log_uid=log_uid, **position)
        .on_conflict_do_update(index_elements=[device_import_state.c.log_uid], set_=position)
    )


def _log_row(log: DeviceImportLog) -> dict[str, Any]:
    return {
        "ts": log.ts,
        "result": log.result.value,
        "readings": log.readings,
        "estimated": log.estimated,
        "records_lost": log.records_lost,
    }


def select_logs(limit: int, before: dt.datetime | None) -> Select[Any]:
    """取り込みの履歴（新しい順に limit 件。before があれば、それより前だけ）。

    読み飛ばす件数（OFFSET）ではなく時刻で続きを指定するので、何ページ目でも limit 件しか読まない。
    """
    query = select(device_imports).order_by(device_imports.c.ts.desc()).limit(limit)
    return query if before is None else query.where(device_imports.c.ts < before)


class DeviceImportRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def get_cursor(self, log_uid: int) -> int | None:
        """次に取り込む記録の id。まだ取り込んだことがなければ None。"""
        state = device_import_state.c
        async with self._database.read() as conn:
            return await conn.scalar(select(state.next_id).where(state.log_uid == log_uid))

    async def list_logs(self, limit: int, before: dt.datetime | None) -> list[DeviceImportLog]:
        async with self._database.read() as conn:
            return [
                DeviceImportLog(
                    ts=row.ts,
                    result=ImportOutcome(row.result),
                    readings=row.readings,
                    estimated=row.estimated,
                    records_lost=row.records_lost,
                )
                for row in await conn.execute(select_logs(limit, before))
            ]

    async def add_log(self, log: DeviceImportLog) -> None:
        """取り込みの履歴を1件残す（つながらなかった回。取り込めた回は save で残す）。"""
        async with self._database.write() as conn:
            await conn.execute(insert(device_imports).values(_log_row(log)))

    async def get_anchors(self, log_uid: int, boots: Collection[int]) -> dict[int, BootAnchor]:
        saved = device_boots.c
        query = select(device_boots).where(saved.log_uid == log_uid, saved.boot.in_(boots))
        async with self._database.read() as conn:
            return {
                row.boot: BootAnchor(boot=row.boot, start=row.start_ts, exact=row.exact)
                for row in await conn.execute(query)
            }

    async def save(
        self,
        log_uid: int,
        readings: Sequence[IndoorReading],
        anchors: Collection[BootAnchor],
        next_id: int,
        log: DeviceImportLog,
    ) -> None:
        """取り込んだ行・起動の開始時刻・次の取り込み位置・履歴と、その日の集計をまとめて保存する。"""
        async with self._database.write() as conn:
            if readings:
                # 同じ時刻の行がすでにあれば何もしない（同じ記録を2回取り込んでも増えない）
                await conn.execute(
                    insert(indoor_readings).on_conflict_do_nothing(),
                    [
                        {
                            "ts": r.ts,
                            "co2_ppm": r.co2_ppm,
                            "temperature_c": r.temperature_c,
                            "humidity_pct": r.humidity_pct,
                            "ts_estimated": r.ts_estimated,
                        }
                        for r in readings
                    ],
                )
            if anchors:
                await conn.execute(
                    _upsert_anchor(),
                    [
                        {"log_uid": log_uid, "boot": a.boot, "start_ts": a.start, "exact": a.exact}
                        for a in anchors
                    ],
                )
            days = {r.ts.astimezone(self._zone).date() for r in readings}
            await refresh_days(conn, days, self._zone)
            await conn.execute(_upsert_cursor(log_uid, next_id))
            await conn.execute(insert(device_imports).values(_log_row(log)))
