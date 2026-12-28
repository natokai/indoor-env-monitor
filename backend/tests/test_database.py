"""DB への接続（DSN-0024）と表の定義（DSN-0023）のテスト。"""

from __future__ import annotations

import asyncio
import datetime as dt
import sqlite3
from contextlib import closing
from pathlib import Path
from typing import Any

import pytest
from sqlalchemy import func, insert, select, text
from sqlalchemy.exc import IntegrityError, OperationalError, SQLAlchemyError, StatementError

from co2_monitor.database import Database, open_database
from co2_monitor.models import WeatherPlace
from co2_monitor.repositories import WeatherRepository
from co2_monitor.schema import (
    daily_conditions,
    device_imports,
    indoor_daily_stats,
    indoor_daily_stats_basis,
    indoor_readings,
    metadata,
    weather_current,
    weather_daily,
    weather_place,
)
from tests.factories import TOKYO_POINT

JST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 3, 12, 0, 0, 123456, tzinfo=dt.UTC)
TODAY = dt.date(2026, 11, 3)


async def test_creates_the_folder_and_every_table(tmp_path: Path) -> None:
    file = tmp_path / "new" / "folder" / "monitor.db"
    database = Database(file)

    await database.create_tables()

    async with database.read() as conn:
        names = set(await conn.scalars(text("SELECT name FROM sqlite_schema WHERE type = 'table'")))
    await database.close()
    assert file.is_file()
    assert names == set(metadata.tables)


async def test_creating_tables_again_keeps_the_data(database: Database) -> None:
    async with database.write() as conn:
        await conn.execute(insert(indoor_readings).values(ts=NOW, co2_ppm=600))

    await database.create_tables()

    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(indoor_readings)) == 1


async def test_columns_added_later_are_filled_in_with_nothing(tmp_path: Path) -> None:
    """前の版が作った DB（weather_place にリンクと名前の列がない）を、そのまま使えるようにする。"""
    file = tmp_path / "monitor.db"
    with closing(sqlite3.connect(file)) as old:
        old.execute(
            "CREATE TABLE weather_place (id INTEGER NOT NULL PRIMARY KEY, latitude REAL NOT NULL,"
            " longitude REAL NOT NULL, jma JSON)"
        )
        old.execute("INSERT INTO weather_place VALUES (1, 35.681, 139.767, NULL)")
        old.commit()

    for _ in range(2):  # 2回目の起動でも失敗しない
        async with open_database(file) as database:
            assert await WeatherRepository(database).get_place() == WeatherPlace(TOKYO_POINT, None)


async def test_times_are_stored_in_utc_with_microseconds(database: Database) -> None:
    async with database.write() as conn:
        await conn.execute(insert(indoor_readings).values(ts=NOW.astimezone(JST), co2_ppm=600))

    async with database.read() as conn:
        ts = await conn.scalar(select(indoor_readings.c.ts))
        raw = await conn.scalar(text("SELECT ts FROM indoor_readings"))
    assert ts == NOW
    assert ts is not None and ts.tzinfo is dt.UTC
    assert raw == 1_793_707_200_123_456


@pytest.mark.parametrize(
    "ts",
    [
        dt.datetime(1, 1, 1, tzinfo=JST),  # UTC に直すと西暦1年より前になる
        dt.datetime(9999, 12, 31, 23, 59, tzinfo=dt.timezone(-dt.timedelta(hours=9))),
    ],
)
async def test_times_at_the_limits_can_be_compared(database: Database, ts: dt.datetime) -> None:
    async with database.read() as conn:
        assert (
            await conn.scalar(select(indoor_readings.c.ts).where(indoor_readings.c.ts == ts))
            is None
        )


async def test_times_without_a_zone_are_rejected(database: Database) -> None:
    with pytest.raises(StatementError, match="time zone"):
        async with database.write() as conn:
            await conn.execute(
                insert(indoor_readings).values(ts=dt.datetime(2026, 11, 3), co2_ppm=600)
            )


async def test_a_failed_write_changes_nothing(database: Database) -> None:
    with pytest.raises(RuntimeError, match="stop"):
        async with database.write() as conn:
            await conn.execute(insert(indoor_readings).values(ts=NOW, co2_ppm=600))
            raise RuntimeError("stop")

    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(indoor_readings)) == 0


async def test_reading_does_not_wait_for_a_writer(database: Database) -> None:
    async with database.write() as writer:
        await writer.execute(insert(indoor_readings).values(ts=NOW, co2_ppm=600))
        async with asyncio.timeout(2), database.read() as reader:
            # 書き込みが終わる前の状態が見える
            assert await reader.scalar(select(func.count()).select_from(indoor_readings)) == 0


async def test_writing_does_not_wait_for_a_reader(database: Database) -> None:
    count = select(func.count()).select_from(indoor_readings)
    async with database.read() as reader:
        assert await reader.scalar(count) == 0
        async with asyncio.timeout(2), database.write() as writer:
            await writer.execute(insert(indoor_readings).values(ts=NOW, co2_ppm=600))
        # 読み始めたときの状態が、読み終わるまで変わらない
        assert await reader.scalar(count) == 0


async def test_writers_wait_for_each_other(database: Database) -> None:
    """読んでから書く処理を同時に走らせても、前の処理の結果を見てから書く。"""

    async def add_next() -> None:
        async with database.write() as conn:
            count = await conn.scalar(select(func.count()).select_from(indoor_readings))
            assert count is not None
            await asyncio.sleep(0)
            await conn.execute(
                insert(indoor_readings).values(ts=NOW + dt.timedelta(minutes=count), co2_ppm=600)
            )

    await asyncio.gather(*(add_next() for _ in range(12)))

    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(indoor_readings)) == 12


async def test_errors_do_not_show_the_stored_values(database: Database) -> None:
    # エラーはログに出るので、体調の記録などの中身を含めない（NFR-0017）
    with pytest.raises(IntegrityError) as excinfo:
        async with database.write() as conn:
            await conn.execute(
                insert(daily_conditions).values(
                    date=TODAY, condition="bad", body_temp_c=99.9, memo="ひみつ", updated_at=NOW
                )
            )
    assert "99.9" not in str(excinfo.value)
    assert "ひみつ" not in str(excinfo.value)


async def test_an_unusable_file_is_a_database_error(tmp_path: Path) -> None:
    file = tmp_path / "monitor.db"
    file.write_text("これは DB ではない" * 100, encoding="utf-8")
    database = Database(file)

    with pytest.raises(SQLAlchemyError):
        await database.create_tables()
    await database.close()


async def test_a_folder_in_place_of_the_file_is_a_database_error(tmp_path: Path) -> None:
    database = Database(tmp_path)

    with pytest.raises(OperationalError):
        await database.create_tables()
    await database.close()


READING = {"ts": NOW}
STATS = {
    "day": TODAY,
    "metric": "co2_ppm",
    "samples": 2,
    "value_sum": 1200.0,
    "min_value": 500.0,
    "min_ts": NOW,
    "max_value": 700.0,
    "max_ts": NOW,
    "out_of_range": 0,
}
CONDITION = {"date": TODAY, "condition": "good", "updated_at": NOW}
IMPORT = {"ts": NOW, "result": "ok", "readings": 0, "estimated": 0, "records_lost": False}
CURRENT = {"ts": NOW, "source": "jma", "fetched_at": NOW}
PLACE = {"id": 1, "latitude": 35.681, "longitude": 139.767, "jma": None}
DAILY = {"date": TODAY, "source": "jma", "fetched_at": NOW}


@pytest.mark.parametrize(
    ("table", "valid", "change"),
    [
        (indoor_readings, READING, {"co2_ppm": -1}),
        (indoor_readings, READING, {"co2_ppm": 40_001}),
        (indoor_readings, READING, {"temperature_c": -10.1}),
        (indoor_readings, READING, {"temperature_c": 60.1}),
        (indoor_readings, READING, {"humidity_pct": -0.1}),
        (indoor_readings, READING, {"humidity_pct": 100.1}),
        (daily_conditions, CONDITION, {"condition": "excellent"}),
        (daily_conditions, CONDITION, {"condition": None}),
        (daily_conditions, CONDITION, {"body_temp_c": 33.9}),
        (daily_conditions, CONDITION, {"body_temp_c": 42.1}),
        (daily_conditions, CONDITION, {"sleep_hours": -0.1}),
        (daily_conditions, CONDITION, {"sleep_hours": 24.1}),
        (daily_conditions, CONDITION, {"memo": "あ" * 501}),
        (device_imports, IMPORT, {"result": "unknown"}),
        (device_imports, IMPORT, {"readings": -1}),
        (device_imports, IMPORT, {"estimated": -1}),
        (weather_current, CURRENT, {"source": "tenki"}),
        (weather_daily, DAILY, {"source": "tenki"}),
        (weather_daily, DAILY, {"precip_prob_max": 101}),
        (weather_place, PLACE, {"id": 2}),
        (weather_place, PLACE, {"latitude": 90.1}),
        (weather_place, PLACE, {"longitude": -180.1}),
        (indoor_daily_stats, STATS, {"metric": "ts"}),
        (indoor_daily_stats, STATS, {"samples": 0}),
        (indoor_daily_stats, STATS, {"out_of_range": 3}),
        (indoor_daily_stats_basis, {"id": 1, "basis": {}, "built_at": NOW}, {"id": 2}),
    ],
)
async def test_invalid_rows_are_rejected(
    database: Database, table: Any, valid: dict[str, Any], change: dict[str, Any]
) -> None:
    with pytest.raises(IntegrityError):
        async with database.write() as conn:
            await conn.execute(insert(table).values({**valid, **change}))

    # 変えた項目だけが原因であること
    async with database.write() as conn:
        await conn.execute(insert(table).values(valid))


async def test_values_at_the_limits_are_accepted(database: Database) -> None:
    async with database.write() as conn:
        await conn.execute(
            insert(indoor_readings),
            [
                {"ts": NOW, "co2_ppm": 0, "temperature_c": -10, "humidity_pct": 0},
                {
                    "ts": NOW + dt.timedelta(minutes=1),
                    "co2_ppm": 40_000,
                    "temperature_c": 60,
                    "humidity_pct": 100,
                },
            ],
        )
        await conn.execute(
            insert(daily_conditions).values(
                {**CONDITION, "body_temp_c": 42.0, "sleep_hours": 24.0, "memo": "あ" * 500}
            )
        )
