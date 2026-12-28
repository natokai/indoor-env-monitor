"""daily_conditions（体調記録）の読み書き。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from typing import Any

from sqlalchemy import ColumnElement, Row, ScalarSelect, func, or_, select, update
from sqlalchemy.dialects.sqlite import insert

from co2_monitor.database import Database
from co2_monitor.models import ConditionDetails, ConditionEntry, ConditionLevel, DailyCondition
from co2_monitor.schema import daily_conditions


def _to_condition(row: Row[Any]) -> DailyCondition:
    return DailyCondition(
        date=row.date,
        condition=ConditionLevel(row.condition),
        body_temp_c=row.body_temp_c,
        sleep_hours=row.sleep_hours,
        memo=row.memo,
        updated_at=row.updated_at,
    )


def _details(entry: ConditionEntry) -> dict[str, Any]:
    return {
        "body_temp_c": entry.body_temp_c,
        "sleep_hours": entry.sleep_hours,
        "memo": entry.memo,
    }


def _to_row(entry: ConditionEntry, updated_at: dt.datetime) -> dict[str, Any]:
    return {
        "date": entry.date,
        "condition": entry.condition.value,
        **_details(entry),
        "updated_at": updated_at,
    }


def _latest_value_before[T](column: ColumnElement[T], date: dt.date) -> ScalarSelect[T]:
    """date より前で、値のある一番近い日の値。"""
    return (
        select(column)
        .where(daily_conditions.c.date < date, column.is_not(None))
        .order_by(daily_conditions.c.date.desc())
        .limit(1)
        .scalar_subquery()
    )


class ConditionRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def upsert(self, entry: ConditionEntry) -> DailyCondition:
        """1日分を保存する。同じ日付は上書きする（FR-0035）。"""
        row = _to_row(entry, dt.datetime.now(dt.UTC))
        statement = (
            insert(daily_conditions)
            .values(row)
            .on_conflict_do_update(index_elements=[daily_conditions.c.date], set_=row)
            .returning(*daily_conditions.c)
        )
        async with self._database.write() as conn:
            return _to_condition((await conn.execute(statement)).one())

    async def add_missing(self, entries: Sequence[ConditionEntry]) -> int:
        """記録のない日にだけ entries を入れる（1つのトランザクション）。入れた件数を返す。"""
        now = dt.datetime.now(dt.UTC)
        added = 0
        async with self._database.write() as conn:
            for entry in entries:
                statement = insert(daily_conditions).values(_to_row(entry, now))
                added += (await conn.execute(statement.on_conflict_do_nothing())).rowcount
        return added

    async def fill_blanks(self, entries: Sequence[ConditionEntry]) -> int:
        """entries の日の記録の空の体温・睡眠時間・メモを entries の値で埋める（FR-0042）。

        1つのトランザクションで行う。値のある項目は変えない（読んだあとで利用者が入れた値も
        変えない）。変わる項目がなければ更新しない（updated_at も変えない）。
        埋めた記録の件数を返す。
        """
        columns = daily_conditions.c
        now = dt.datetime.now(dt.UTC)
        filled = 0
        async with self._database.write() as conn:
            for entry in entries:
                known = {
                    name: value for name, value in _details(entry).items() if value is not None
                }
                if not known:
                    continue
                statement = (
                    update(daily_conditions)
                    .where(
                        columns.date == entry.date,
                        or_(*(columns[name].is_(None) for name in known)),
                    )
                    .values(
                        {name: func.coalesce(columns[name], value) for name, value in known.items()}
                    )
                    .values(updated_at=now)
                )
                filled += (await conn.execute(statement)).rowcount
        return filled

    async def latest_details_before(self, date: dt.date) -> ConditionDetails:
        """date より前で、項目ごとに値のある一番近い日の体温・睡眠時間・メモ（FR-0042）。"""
        columns = daily_conditions.c
        query = select(
            _latest_value_before(columns.body_temp_c, date).label("body_temp_c"),
            _latest_value_before(columns.sleep_hours, date).label("sleep_hours"),
            _latest_value_before(columns.memo, date).label("memo"),
        )
        async with self._database.read() as conn:
            row = (await conn.execute(query)).one()
        return ConditionDetails(
            body_temp_c=row.body_temp_c, sleep_hours=row.sleep_hours, memo=row.memo
        )

    async def list_range(self, start: dt.date, end: dt.date) -> list[DailyCondition]:
        """期間 [start, end]（両端を含む）の体調記録。"""
        return await self._list(daily_conditions.c.date.between(start, end))

    async def list_until(self, end: dt.date) -> list[DailyCondition]:
        """end（含む）までのすべての体調記録（日付順。1日1件なので10年でも約3,650件）。"""
        return await self._list(daily_conditions.c.date <= end)

    async def _list(self, condition: ColumnElement[bool]) -> list[DailyCondition]:
        query = select(daily_conditions).where(condition).order_by(daily_conditions.c.date)
        async with self._database.read() as conn:
            return [_to_condition(row) for row in await conn.execute(query)]
