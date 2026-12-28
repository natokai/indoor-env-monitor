"""体調記録（FR-0035 / FR-0041 / FR-0042）の保存のテスト。"""

from __future__ import annotations

import datetime as dt

import pytest
from sqlalchemy import update

from co2_monitor.database import Database
from co2_monitor.models import (
    ConditionDetails,
    ConditionEntry,
    ConditionLevel,
)
from co2_monitor.repositories import ConditionRepository
from co2_monitor.schema import daily_conditions

GOOD, NORMAL, BAD = ConditionLevel.GOOD, ConditionLevel.NORMAL, ConditionLevel.BAD
LONG_AGO = dt.datetime(2020, 1, 1, tzinfo=dt.UTC)


def day(n: int) -> dt.date:
    return dt.date(2020, 1, n)


def entry(
    n: int,
    condition: ConditionLevel = NORMAL,
    body_temp_c: float | None = None,
    sleep_hours: float | None = None,
    memo: str | None = None,
) -> ConditionEntry:
    return ConditionEntry(day(n), condition, body_temp_c, sleep_hours, memo)


@pytest.fixture
def conditions(database: Database) -> ConditionRepository:
    return ConditionRepository(database)


async def entries(conditions: ConditionRepository) -> list[ConditionEntry]:
    return [record.entry for record in await conditions.list_until(day(31))]


async def test_upsert_returns_and_replaces_the_record(conditions: ConditionRepository) -> None:
    before = dt.datetime.now(dt.UTC)
    first = await conditions.upsert(entry(1, GOOD, 36.5, 7.5, "よく眠れた"))
    second = await conditions.upsert(entry(1, BAD, None, 6.0))

    assert first.entry == entry(1, GOOD, 36.5, 7.5, "よく眠れた")
    assert second.entry == entry(1, BAD, None, 6.0)  # 空にした項目も上書きする
    assert before <= first.updated_at <= second.updated_at <= dt.datetime.now(dt.UTC)
    assert await conditions.list_range(day(1), day(1)) == [second]


async def test_text_is_stored_as_data(conditions: ConditionRepository) -> None:
    memo = '\'); DROP TABLE daily_conditions; -- %s :memo "😀"\n2行目'
    await conditions.upsert(entry(1, memo=memo))

    assert await entries(conditions) == [entry(1, memo=memo)]


async def test_ranges_include_both_ends_in_date_order(conditions: ConditionRepository) -> None:
    for n in (4, 2, 3, 1):
        await conditions.upsert(entry(n))

    assert [r.date for r in await conditions.list_range(day(2), day(3))] == [day(2), day(3)]
    assert [r.date for r in await conditions.list_until(day(2))] == [day(1), day(2)]


async def test_add_missing_does_not_change_existing_days(conditions: ConditionRepository) -> None:
    await conditions.upsert(entry(2, BAD, memo="頭痛"))

    assert await conditions.add_missing([entry(1), entry(2), entry(3)]) == 2
    assert await conditions.add_missing([]) == 0
    assert await entries(conditions) == [entry(1), entry(2, BAD, memo="頭痛"), entry(3)]


async def test_fill_blanks_changes_only_blank_details(
    database: Database, conditions: ConditionRepository
) -> None:
    await conditions.upsert(entry(1, GOOD, sleep_hours=8.0))
    await conditions.upsert(entry(2, BAD, 37.2, 5.0, "頭痛"))
    async with database.write() as conn:
        await conn.execute(update(daily_conditions).values(updated_at=LONG_AGO))

    filled = await conditions.fill_blanks(
        [
            entry(1, NORMAL, 36.5, 6.0, "前のメモ"),
            entry(2, NORMAL, 36.5, 6.0, "前のメモ"),  # 空の項目がない
            entry(3, NORMAL, 36.5),  # 記録がない
        ]
    )

    assert filled == 1
    records = await conditions.list_until(day(31))
    assert [r.entry for r in records] == [
        entry(1, GOOD, 36.5, 8.0, "前のメモ"),
        entry(2, BAD, 37.2, 5.0, "頭痛"),
    ]
    # 変わらなかった記録は、更新した時刻も変えない
    assert records[0].updated_at > LONG_AGO
    assert records[1].updated_at == LONG_AGO


async def test_fill_blanks_without_a_new_value_changes_nothing(
    conditions: ConditionRepository,
) -> None:
    await conditions.upsert(entry(1, GOOD, 36.5))

    assert await conditions.fill_blanks([entry(1, GOOD, 36.9)]) == 0
    assert await conditions.fill_blanks([entry(1, GOOD)]) == 0


async def test_latest_details_come_from_the_nearest_day_with_a_value(
    conditions: ConditionRepository,
) -> None:
    await conditions.upsert(entry(1, GOOD, 36.1, 6.0, "古い"))
    await conditions.upsert(entry(2, BAD, 37.0))
    await conditions.upsert(entry(3, GOOD, 36.9, 9.0, "その日の値は使わない"))

    assert await conditions.latest_details_before(day(3)) == ConditionDetails(37.0, 6.0, "古い")
    assert await conditions.latest_details_before(day(1)) == ConditionDetails()
