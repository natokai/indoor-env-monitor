"""自動の取り込みの間隔（FR-0067）の保存のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import pytest
from sqlalchemy import func, insert, select
from sqlalchemy.exc import IntegrityError

from co2_monitor.database import Database
from co2_monitor.repositories import ImportIntervalRepository
from co2_monitor.schema import import_interval


@pytest.fixture
def intervals(database: Database) -> ImportIntervalRepository:
    return ImportIntervalRepository(database)


async def test_the_default_is_used_at_first(intervals: ImportIntervalRepository) -> None:
    assert await intervals.get() == 10


async def test_only_the_latest_interval_is_kept(
    database: Database, intervals: ImportIntervalRepository
) -> None:
    for minutes in [1, 60, 15]:
        await intervals.save(minutes)
        assert await intervals.get() == minutes

    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(import_interval)) == 1


@pytest.mark.parametrize("row", [{"id": 2}, {"interval_min": 0}, {"interval_min": 61}])
async def test_an_invalid_interval_is_rejected(database: Database, row: dict[str, int]) -> None:
    with pytest.raises(IntegrityError):
        async with database.write() as conn:
            await conn.execute(insert(import_interval).values({"id": 1, "interval_min": 10, **row}))
