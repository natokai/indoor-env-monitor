"""基準値の設定（FR-0065）のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import insert, select, update
from sqlalchemy.exc import IntegrityError

from co2_monitor.database import Database
from co2_monitor.models import (
    ComfortRange,
    ComfortRanges,
    DeviceImportLog,
    ImportOutcome,
    IndoorCorrection,
    IndoorReading,
    Metric,
    MetricAggregate,
)
from co2_monitor.repositories import (
    ComfortRangesRepository,
    DailyStatsRepository,
    DeviceImportRepository,
    IndoorCorrectionRepository,
    IndoorReadingRepository,
)
from co2_monitor.schema import comfort_ranges, indoor_daily_stats, indoor_daily_stats_basis

TOKYO = ZoneInfo("Asia/Tokyo")
STRICT = ComfortRanges(
    co2_max_ppm=800,
    temperature_min_c=20.5,
    temperature_max_c=24.5,
    humidity_min_pct=45,
    humidity_max_pct=55,
)


def jst(day: int, hour: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, tzinfo=TOKYO)


async def store(database: Database, readings: Sequence[IndoorReading]) -> None:
    log = DeviceImportLog(readings[-1].ts, ImportOutcome.OK, len(readings), 0, False)
    await DeviceImportRepository(database, TOKYO).save(1, readings, [], 1, log)


def counts(aggregates: dict[Metric, MetricAggregate]) -> list[int]:
    return [aggregates[metric].out_of_range for metric in Metric]


@pytest.fixture
def ranges(database: Database) -> ComfortRangesRepository:
    return ComfortRangesRepository(database, TOKYO)


@pytest.fixture
def indoor(database: Database) -> IndoorReadingRepository:
    return IndoorReadingRepository(database, TOKYO)


# --- 値 --------------------------------------------------------------------------


def test_the_defaults_match_the_spec() -> None:
    # FR-0065：CO2 は 1,000ppm 以下、温度 18〜28℃、湿度 40〜70%
    defaults = ComfortRanges()
    assert defaults.of(Metric.CO2) == ComfortRange(minimum=None, maximum=1000)
    assert defaults.of(Metric.TEMPERATURE) == ComfortRange(minimum=18, maximum=28)
    assert defaults.of(Metric.HUMIDITY) == ComfortRange(minimum=40, maximum=70)


@pytest.mark.parametrize(
    "bounds",
    [
        {"temperature_min_c": 28.0},
        {"temperature_min_c": 28.1},
        {"humidity_max_pct": 40},
        {"humidity_max_pct": 39},
    ],
)
def test_a_minimum_must_be_below_its_maximum(bounds: dict[str, int]) -> None:
    with pytest.raises(ValueError, match="minimum must be below"):
        ComfortRanges(**bounds)


# --- 保存 ------------------------------------------------------------------------


async def test_the_defaults_are_used_at_first(ranges: ComfortRangesRepository) -> None:
    assert await ranges.get() == ComfortRanges()


async def test_the_latest_ranges_are_kept(ranges: ComfortRangesRepository) -> None:
    for saved in [STRICT, ComfortRanges(co2_max_ppm=1500), ComfortRanges()]:
        await ranges.save(saved)
        assert await ranges.get() == saved


@pytest.mark.parametrize(
    "change",
    [
        {"id": 2},
        {"co2_max_ppm": -1},
        {"co2_max_ppm": 40_001},
        {"temperature_min_c": -10.1},
        {"temperature_max_c": 60.1},
        {"temperature_min_c": 28.0},
        {"humidity_min_pct": -1},
        {"humidity_max_pct": 101},
        {"humidity_max_pct": 40},
    ],
)
async def test_invalid_ranges_are_rejected(database: Database, change: dict[str, float]) -> None:
    valid = {
        "id": 1,
        "co2_max_ppm": 1000,
        "temperature_min_c": 18.0,
        "temperature_max_c": 28.0,
        "humidity_min_pct": 40,
        "humidity_max_pct": 70,
    }
    with pytest.raises(IntegrityError):
        async with database.write() as conn:
            await conn.execute(insert(comfort_ranges).values({**valid, **change}))
    async with database.write() as conn:
        await conn.execute(insert(comfort_ranges).values(valid))


# --- 集計への反映 ------------------------------------------------------------------


async def test_past_and_new_records_are_counted_with_the_new_ranges(
    database: Database, ranges: ComfortRangesRepository, indoor: IndoorReadingRepository
) -> None:
    await store(
        database,
        [IndoorReading(jst(1, 9), 800, 20.5, 45.0), IndoorReading(jst(1, 10), 801, 20.4, 55.1)],
    )
    first, last = dt.date(2026, 11, 1), dt.date(2026, 11, 3)
    assert counts(await indoor.summarize_days(first, last)) == [0, 0, 0]

    await ranges.save(STRICT)
    # ちょうど基準の値は、基準の中
    assert counts(await indoor.summarize_days(first, last)) == [1, 1, 1]

    await store(database, [IndoorReading(jst(2, 9), 900, 24.6, 44.9)])
    assert counts(await indoor.summarize_days(first, last)) == [2, 2, 2]
    assert counts(await indoor.summarize_range(jst(1), jst(3))) == [2, 2, 2]


async def test_the_ranges_are_compared_with_the_corrected_values(
    database: Database, ranges: ComfortRangesRepository, indoor: IndoorReadingRepository
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 830, 25.0, 50.0)])
    await ranges.save(STRICT)
    await IndoorCorrectionRepository(database, TOKYO).save(IndoorCorrection(-30, -0.5, 0))

    days = await indoor.summarize_days(dt.date(2026, 11, 1), dt.date(2026, 11, 2))
    assert counts(days) == [0, 0, 0]


async def test_saving_the_same_ranges_does_not_rebuild_the_daily_stats(
    database: Database, ranges: ComfortRangesRepository
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 800, 24.1, 50.2)])
    await ranges.save(STRICT)
    async with database.write() as conn:
        await conn.execute(update(indoor_daily_stats).values(value_sum=1))

    await ranges.save(STRICT)

    async with database.read() as conn:
        assert set(await conn.scalars(select(indoor_daily_stats.c.value_sum))) == {1}


async def test_the_ranges_are_not_saved_when_the_daily_stats_cannot_be_rebuilt(
    database: Database, ranges: ComfortRangesRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def fail(*_: object) -> None:
        raise RuntimeError("stop")

    monkeypatch.setattr("co2_monitor.repositories.comfort_ranges.rebuild_all", fail)
    with pytest.raises(RuntimeError, match="stop"):
        await ranges.save(STRICT)

    assert await ranges.get() == ComfortRanges()


async def test_a_restart_after_a_change_does_not_rebuild_again(
    database: Database, ranges: ComfortRangesRepository
) -> None:
    await ranges.save(STRICT)

    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is False


async def test_the_basis_saved_by_the_previous_version_is_still_valid(database: Database) -> None:
    """基準値をファイルに書いていた版の DB を開いても、集計を作り直さない。"""
    basis = {
        "time_zone": "Asia/Tokyo",
        "comfort_ranges": {
            "co2_ppm": {"min": None, "max": 1000.0},
            "temperature_c": {"min": 18.0, "max": 28.0},
            "humidity_pct": {"min": 40.0, "max": 70.0},
        },
    }
    async with database.write() as conn:
        await conn.execute(
            insert(indoor_daily_stats_basis).values(id=1, basis=basis, built_at=jst(1))
        )

    assert await DailyStatsRepository(database, TOKYO).rebuild_if_stale() is False
