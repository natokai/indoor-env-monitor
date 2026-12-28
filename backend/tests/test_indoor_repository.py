"""室内の値の保存と集計（FR-0019 / FR-0051 / DSN-0029）のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import asdict
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, insert, select, update

from co2_monitor.database import Database
from co2_monitor.models import (
    BootAnchor,
    Bucket,
    ComfortRanges,
    DeviceImportLog,
    ImportOutcome,
    IndoorReading,
    Metric,
    MetricAggregate,
    ValueAt,
)
from co2_monitor.repositories import (
    DailyStatsRepository,
    DeviceImportRepository,
    IndoorReadingRepository,
)
from co2_monitor.repositories.device_import import select_logs
from co2_monitor.schema import (
    comfort_ranges,
    device_imports,
    indoor_daily_stats,
    indoor_daily_stats_basis,
    indoor_readings,
)
from co2_monitor.services.indoor_summary import summarize_indoor

TOKYO = ZoneInfo("Asia/Tokyo")
LOG_UID = 4_000_000_000  # 32ビットの符号なし整数の番号も入る


def jst(day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=TOKYO)


def reading(
    ts: dt.datetime,
    co2: int | None = None,
    temperature: float | None = None,
    humidity: float | None = None,
    *,
    estimated: bool = False,
) -> IndoorReading:
    return IndoorReading(ts, co2, temperature, humidity, estimated)


def ok_log(ts: dt.datetime, readings: int = 0) -> DeviceImportLog:
    return DeviceImportLog(
        ts=ts, result=ImportOutcome.OK, readings=readings, estimated=0, records_lost=False
    )


async def save(
    database: Database,
    readings: Sequence[IndoorReading],
    *,
    anchors: Sequence[BootAnchor] = (),
    next_id: int = 1,
    log_ts: dt.datetime | None = None,
) -> None:
    await DeviceImportRepository(database, TOKYO).save(
        LOG_UID, readings, anchors, next_id, ok_log(log_ts or jst(30), len(readings))
    )


@pytest.fixture
def indoor(database: Database) -> IndoorReadingRepository:
    return IndoorReadingRepository(database, TOKYO)


@pytest.fixture
def imports(database: Database) -> DeviceImportRepository:
    return DeviceImportRepository(database, TOKYO)


# --- 取り込み --------------------------------------------------------------------


async def test_nothing_is_stored_at_first(
    indoor: IndoorReadingRepository, imports: DeviceImportRepository
) -> None:
    assert await indoor.get_latest() is None
    assert await imports.get_cursor(LOG_UID) is None
    assert await imports.get_anchors(LOG_UID, [1]) == {}
    assert await imports.get_anchors(LOG_UID, []) == {}
    assert await imports.list_logs(10, None) == []


async def test_save_stores_everything_together(
    database: Database, indoor: IndoorReadingRepository, imports: DeviceImportRepository
) -> None:
    anchor = BootAnchor(boot=7, start=jst(1), exact=True)

    await save(
        database,
        [reading(jst(2), 700, 22.3, 45.1), reading(jst(1), 600)],
        anchors=[anchor],
        next_id=300,
        log_ts=jst(3),
    )

    assert await indoor.get_latest() == reading(jst(2), 700, 22.3, 45.1)
    assert await imports.get_cursor(LOG_UID) == 300
    assert await imports.get_cursor(1) is None
    assert await imports.get_anchors(LOG_UID, [7, 8]) == {7: anchor}
    assert await imports.get_anchors(1, [7]) == {}
    assert await imports.list_logs(10, None) == [ok_log(jst(3), 2)]


async def test_a_failed_save_leaves_nothing_behind(
    database: Database, indoor: IndoorReadingRepository, imports: DeviceImportRepository
) -> None:
    await imports.add_log(ok_log(jst(3)))

    # 履歴は最後に書く。同じ時刻の履歴があるので失敗し、先に書いた分も取り消される
    with pytest.raises(Exception, match="UNIQUE"):
        await save(database, [reading(jst(1), 600)], next_id=300, log_ts=jst(3))

    assert await indoor.get_latest() is None
    assert await imports.get_cursor(LOG_UID) is None


async def test_saving_the_same_records_twice_keeps_the_first(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1), 600)], log_ts=jst(3))
    await save(database, [reading(jst(1), 999), reading(jst(1, 1), 700)], log_ts=jst(4))

    rows = await indoor.list_series(jst(1), jst(2), Bucket.RAW)
    assert [r.co2_ppm for r in rows] == [600, 700]


async def test_an_estimated_time_is_marked(database: Database) -> None:
    await save(database, [reading(jst(1), 600, estimated=True), reading(jst(2), 600)])

    async with database.read() as conn:
        marks = await conn.scalars(
            select(indoor_readings.c.ts_estimated).order_by(indoor_readings.c.ts)
        )
        assert list(marks) == [True, False]


@pytest.mark.parametrize(
    ("first_exact", "second_exact", "expected_day"),
    [(True, False, 1), (True, True, 2), (False, False, 2), (False, True, 2)],
)
async def test_an_exact_start_is_not_replaced_by_an_estimate(
    database: Database,
    imports: DeviceImportRepository,
    first_exact: bool,
    second_exact: bool,
    expected_day: int,
) -> None:
    await save(database, [], anchors=[BootAnchor(7, jst(1), first_exact)], log_ts=jst(3))
    await save(database, [], anchors=[BootAnchor(7, jst(2), second_exact)], log_ts=jst(4))

    anchors = await imports.get_anchors(LOG_UID, [7])
    assert anchors[7].start == jst(expected_day)
    assert anchors[7].exact is (first_exact or second_exact)


async def test_logs_are_paged_newest_first_without_gaps_or_repeats(
    imports: DeviceImportRepository,
) -> None:
    for day in (2, 5, 1, 4, 3):
        await imports.add_log(DeviceImportLog.failed(jst(day)))

    first = await imports.list_logs(2, None)
    # 読んでいる間に新しい履歴が増えても、続きはずれない
    await imports.add_log(DeviceImportLog.failed(jst(6)))
    second = await imports.list_logs(2, first[-1].ts)
    third = await imports.list_logs(2, second[-1].ts)

    assert [log.ts for log in (*first, *second, *third)] == [jst(day) for day in (5, 4, 3, 2, 1)]


async def test_a_page_of_logs_reads_only_its_rows(database: Database) -> None:
    async with database.read() as conn:
        query = select_logs(50, jst(3)).compile(
            dialect=conn.dialect, compile_kwargs={"literal_binds": True}
        )
        plan = [row.detail for row in await conn.exec_driver_sql(f"EXPLAIN QUERY PLAN {query}")]

    # 主キーで続きの位置へ直接進む（全件の走査も並べ替えもしない）
    assert plan == ["SEARCH device_imports USING INTEGER PRIMARY KEY (rowid<?)"]


async def test_the_whole_device_can_be_imported_at_once(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    # 端末の記録領域いっぱい（約93日分）のうち20日分。1回の問い合わせで渡せる値の数を超えない
    start = jst(1)
    rows = [reading(start + dt.timedelta(minutes=i), 600, 20.0, 50.0) for i in range(20 * 1440)]

    await save(database, rows)

    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(indoor_readings)) == len(rows)
        assert await conn.scalar(select(func.count()).select_from(indoor_daily_stats)) == 20 * 3
        assert await conn.scalar(select(func.count()).select_from(device_imports)) == 1


# --- 推移 ------------------------------------------------------------------------


async def test_raw_series_includes_the_start_and_excludes_the_end(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1, h), 600 + h) for h in range(4)])

    rows = await indoor.list_series(jst(1, 1), jst(1, 3), Bucket.RAW)
    assert [r.co2_ppm for r in rows] == [601, 602]
    assert rows[0].ts == jst(1, 1)


async def test_hourly_average_ignores_missing_values(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(
        database,
        [
            reading(jst(1, 9, 0), 600, 22.2),
            reading(jst(1, 9, 30), 601, 22.3),
            reading(jst(1, 9, 59), None, None, 50.0),
            reading(jst(1, 11, 0), 700),
        ],
    )

    # 平均は四捨五入（600.5 → 601、22.25 → 22.3）。記録のない10時は出さない
    assert await indoor.list_series(jst(1), jst(2), Bucket.HOUR) == [
        reading(jst(1, 9), 601, 22.3, 50.0),
        reading(jst(1, 11), 700),
    ]


async def test_hourly_average_uses_only_the_requested_range(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1, 9, m), 600 + m) for m in (0, 20, 40)])

    rows = await indoor.list_series(jst(1, 9, 20), jst(1, 9, 40), Bucket.HOUR)
    assert rows == [reading(jst(1, 9), 620)]


async def test_daily_average_covers_whole_days(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(
        database,
        [
            reading(jst(1, 23, 59), 500),
            reading(jst(2, 0), 600, 20.0),
            reading(jst(2, 23, 59), 701, 20.1),
            reading(jst(3, 0), 800),
            reading(jst(4, 0), 900),
        ],
    )

    # from・to を含む日を、日単位で返す（to ちょうど0時の日は含めない）
    assert await indoor.list_series(jst(2, 12), jst(4), Bucket.DAY) == [
        reading(jst(2), 651, 20.1),
        reading(jst(3), 800),
    ]


@pytest.mark.parametrize("bucket", list(Bucket))
async def test_an_empty_range_has_no_points(
    indoor: IndoorReadingRepository, bucket: Bucket
) -> None:
    assert await indoor.list_series(jst(1), jst(5), bucket) == []


async def test_a_huge_range_costs_only_as_much_as_the_data(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1, 9), 600)])

    start = dt.datetime(2, 1, 1, tzinfo=dt.UTC)
    end = dt.datetime(9998, 1, 1, tzinfo=dt.UTC)
    assert await indoor.list_series(start, end, Bucket.HOUR) == [reading(jst(1, 9), 600)]


# --- 期間の数値 --------------------------------------------------------------------


async def test_summarize_range(database: Database, indoor: IndoorReadingRepository) -> None:
    await save(
        database,
        [
            reading(jst(1, 1), 1000, 18.0),
            reading(jst(1, 2), 1001, 17.9),
            reading(jst(1, 3), 500, 28.0),
            reading(jst(1, 4), 500, 28.1),
            reading(jst(1, 5), 1001),
            reading(jst(1, 6), 9999),  # 期間の外
        ],
    )

    result = await indoor.summarize_range(jst(1, 1), jst(1, 6))

    # 値のない湿度は入らない。最高・最低は、同じ値なら最初の時刻
    assert result.keys() == {Metric.CO2, Metric.TEMPERATURE}
    assert result[Metric.CO2] == MetricAggregate(
        samples=5,
        value_sum=4002,
        minimum=ValueAt(500, jst(1, 3)),
        maximum=ValueAt(1001, jst(1, 2)),
        out_of_range=2,
    )
    temperature = result[Metric.TEMPERATURE]
    assert temperature.value_sum == pytest.approx(92.0)
    assert (temperature.minimum, temperature.maximum) == (
        ValueAt(17.9, jst(1, 2)),
        ValueAt(28.1, jst(1, 4)),
    )
    assert temperature.out_of_range == 2


async def test_summarize_days_keeps_the_first_time_of_equal_values(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(
        database,
        [
            reading(jst(d, h), co2)
            for d, h, co2 in [(1, 5, 500), (2, 3, 500), (2, 4, 1200), (3, 1, 1)]
        ],
    )

    assert await indoor.summarize_days(dt.date(2026, 11, 1), dt.date(2026, 11, 3)) == {
        Metric.CO2: MetricAggregate(
            samples=3,
            value_sum=2200,
            minimum=ValueAt(500, jst(1, 5)),
            maximum=ValueAt(1200, jst(2, 4)),
            out_of_range=1,
        )
    }
    assert await indoor.summarize_days(dt.date(2026, 12, 1), dt.date(2026, 12, 3)) == {}


async def test_summary_from_daily_stats_equals_the_summary_from_raw_data(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    """日ごとの集計を使っても、生データをすべて数えたときと同じ値になる（DSN-0032）。"""
    rows = [
        reading(
            jst(1) + dt.timedelta(minutes=7 * i),
            400 + (i * 37) % 900,
            15 + (i * 13 % 160) / 10,
            30 + (i * 29 % 500) / 10,
        )
        for i in range(1000)
    ]
    await save(database, rows)
    start, end = jst(1, 13, 30), jst(5, 7, 10)

    combined = await summarize_indoor(indoor, start, end, zone=TOKYO, record_interval_min=1)
    raw = await indoor.summarize_range(start, end)

    co2, temperature, humidity = (raw[metric].to_summary(1) for metric in Metric)
    assert combined.co2_ppm == co2
    assert combined.temperature_c is not None and combined.humidity_pct is not None
    assert combined.temperature_c.average == pytest.approx(temperature.average)
    assert combined.temperature_c.minimum == temperature.minimum
    assert combined.temperature_c.maximum == temperature.maximum
    assert combined.temperature_c.out_of_range_minutes == temperature.out_of_range_minutes
    assert combined.humidity_pct.maximum == humidity.maximum
    assert combined.humidity_pct.out_of_range_minutes == humidity.out_of_range_minutes


# --- 日ごとの集計の作り直し -----------------------------------------------------------


async def test_a_late_import_recalculates_only_its_days(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1, 1), 600), reading(jst(2, 1), 600)], log_ts=jst(3))
    async with database.write() as conn:  # 計算し直さない日は、この印が残る
        await conn.execute(update(indoor_daily_stats).values(value_sum=1))

    await save(database, [reading(jst(2, 2), 800)], log_ts=jst(4))

    rows = await indoor.list_series(jst(1), jst(3), Bucket.DAY)
    assert [r.co2_ppm for r in rows] == [1, 700]


async def test_rebuild_runs_only_when_the_basis_changed(
    database: Database, indoor: IndoorReadingRepository
) -> None:
    await save(database, [reading(jst(1, 1), 900, 20.0), reading(jst(3, 1), 1100)])
    async with database.write() as conn:
        await conn.execute(update(indoor_daily_stats).values(value_sum=1))

    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is True
    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is False
    rows = await indoor.list_series(jst(1), jst(4), Bucket.DAY)
    assert [(r.ts, r.co2_ppm) for r in rows] == [(jst(1), 900), (jst(3), 1100)]

    changed = {**asdict(ComfortRanges()), "co2_max_ppm": 800}
    async with database.write() as conn:
        await conn.execute(insert(comfort_ranges).values(id=1, **changed))
    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is True
    days = await indoor.summarize_days(dt.date(2026, 11, 1), dt.date(2026, 11, 4))
    assert days[Metric.CO2].out_of_range == 2
    async with database.read() as conn:
        assert await conn.scalar(select(func.count()).select_from(indoor_daily_stats_basis)) == 1


async def test_rebuild_follows_the_time_zone(database: Database) -> None:
    await save(database, [reading(jst(2, 1), 600)])  # UTC では 11/1 16:00

    assert await DailyStatsRepository(database, ZoneInfo("UTC")).rebuild_if_stale() is True

    async with database.read() as conn:
        assert list(await conn.scalars(select(indoor_daily_stats.c.day))) == [dt.date(2026, 11, 1)]


async def test_rebuild_without_any_reading(database: Database) -> None:
    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is True
    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is False
