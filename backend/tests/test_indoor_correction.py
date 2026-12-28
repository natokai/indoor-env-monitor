"""測定値の補正（FR-0063）のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy import func, insert, select, update
from sqlalchemy.exc import IntegrityError

from co2_monitor.database import Database
from co2_monitor.models import (
    Bucket,
    DeviceImportLog,
    ImportOutcome,
    IndoorCorrection,
    IndoorReading,
    Metric,
)
from co2_monitor.repositories import (
    DailyStatsRepository,
    DeviceImportRepository,
    IndoorCorrectionRepository,
    IndoorReadingRepository,
)
from co2_monitor.schema import indoor_correction, indoor_daily_stats, indoor_readings
from co2_monitor.services.indoor_summary import summarize_indoor

TOKYO = ZoneInfo("Asia/Tokyo")
NONE = IndoorCorrection()


def jst(day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=TOKYO)


async def store(database: Database, readings: Sequence[IndoorReading]) -> None:
    log = DeviceImportLog(readings[-1].ts, ImportOutcome.OK, len(readings), 0, False)
    await DeviceImportRepository(database, TOKYO).save(1, readings, [], 1, log)


@pytest.fixture
def corrections(database: Database) -> IndoorCorrectionRepository:
    return IndoorCorrectionRepository(database, TOKYO)


@pytest.fixture
def indoor(database: Database) -> IndoorReadingRepository:
    return IndoorReadingRepository(database, TOKYO)


async def test_nothing_is_corrected_at_first(corrections: IndoorCorrectionRepository) -> None:
    assert await corrections.get() == NONE


async def test_the_latest_correction_is_kept(corrections: IndoorCorrectionRepository) -> None:
    for correction in [IndoorCorrection(-30, -1.2, 4), IndoorCorrection(15, 0.0, -2)]:
        await corrections.save(correction)
        assert await corrections.get() == correction


async def test_every_reading_is_shown_with_the_correction(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    before = IndoorReading(jst(1, 9), 800, 24.1, 50.2)
    after = IndoorReading(jst(1, 10), 900, 25.3, 51.0)
    await store(database, [before])
    await corrections.save(IndoorCorrection(co2_ppm=-30, temperature_c=-1.2, humidity_pct=4))
    await store(database, [after])

    shown = [
        IndoorReading(jst(1, 9), 770, 22.9, 54.2),
        IndoorReading(jst(1, 10), 870, 24.1, 55.0),
    ]
    assert await indoor.list_series(jst(1), jst(2), Bucket.RAW) == shown
    assert await indoor.list_series(jst(1), jst(2), Bucket.HOUR) == shown
    assert await indoor.list_series(jst(1), jst(2), Bucket.DAY) == [
        IndoorReading(jst(1), 820, 23.5, 54.6)
    ]
    assert await indoor.get_latest() == shown[-1]


async def test_the_measured_values_are_kept(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    measured = IndoorReading(jst(1, 9), 800, 24.1, 50.2)
    await store(database, [measured])
    await corrections.save(IndoorCorrection(-30, -1.2, 4))

    assert await indoor.get_latest_measured() == measured
    await corrections.save(NONE)
    assert await indoor.list_series(jst(1), jst(2), Bucket.RAW) == [measured]
    assert await indoor.list_series(jst(1), jst(2), Bucket.DAY) == [
        IndoorReading(jst(1), 800, 24.1, 50.2)
    ]


async def test_there_is_no_measured_value_at_first(indoor: IndoorReadingRepository) -> None:
    assert await indoor.get_latest_measured() is None


async def test_missing_values_stay_missing(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    empty = IndoorReading(jst(1, 9), None, None, None)
    await store(database, [empty])
    await corrections.save(IndoorCorrection(100, 1.0, 5))

    assert await indoor.get_latest() == empty
    assert await indoor.summarize_range(jst(1), jst(2)) == {}


async def test_corrected_values_stay_in_the_valid_range(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    await store(
        database,
        [IndoorReading(jst(1, 9), 40, -9.5, 3.0), IndoorReading(jst(1, 10), 39_990, 59.5, 98.0)],
    )

    await corrections.save(IndoorCorrection(-100, -2.0, -5))
    low = (await indoor.list_series(jst(1), jst(2), Bucket.RAW))[0]
    await corrections.save(IndoorCorrection(100, 2.0, 5))
    high = (await indoor.list_series(jst(1), jst(2), Bucket.RAW))[1]

    assert low == IndoorReading(jst(1, 9), 0, -10, 0)
    assert high == IndoorReading(jst(1, 10), 40_000, 60, 100)


@pytest.mark.parametrize("amount", [-9.9, -1.2, -0.3, 0.1, 0.7, 10.0])
async def test_corrected_values_have_no_calculation_error(
    database: Database,
    corrections: IndoorCorrectionRepository,
    indoor: IndoorReadingRepository,
    amount: float,
) -> None:
    """小数1桁のどの温度でも、10進数で足した値とぴったり同じになる（0℃ より低くても）。"""
    tenths = range(-100, 601)
    await store(
        database,
        [
            IndoorReading(jst(1) + dt.timedelta(minutes=n), None, tenth / 10, None)
            for n, tenth in enumerate(tenths)
        ],
    )
    await corrections.save(IndoorCorrection(temperature_c=amount))

    shown = await indoor.list_series(jst(1), jst(2), Bucket.RAW)
    assert [r.temperature_c for r in shown] == [
        min(max(tenth + round(amount * 10), -100), 600) / 10 for tenth in tenths
    ]


async def test_time_outside_the_comfort_range_follows_the_correction(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    # 28.3 − 0.3 は、小数の誤差で 28 をわずかに超えることがある。ちょうど 28.0 は範囲の中
    await store(
        database,
        [
            IndoorReading(jst(1, 9), 1010, 28.3, 39.0),
            IndoorReading(jst(1, 10), 1050, 28.4, 60.0),
        ],
    )
    await corrections.save(IndoorCorrection(-10, -0.3, 1))

    raw = await indoor.summarize_range(jst(1), jst(2))
    days = await indoor.summarize_days(dt.date(2026, 11, 1), dt.date(2026, 11, 2))
    assert raw == days
    assert {metric: a.out_of_range for metric, a in raw.items()} == {
        Metric.CO2: 1,
        Metric.TEMPERATURE: 1,
        Metric.HUMIDITY: 0,
    }
    assert raw[Metric.TEMPERATURE].minimum.value == 28.0
    assert raw[Metric.TEMPERATURE].maximum.ts == jst(1, 10)


async def test_the_summary_joins_corrected_days_and_hours(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    await store(
        database, [IndoorReading(jst(day, 12), 600 + day, 20.0, 50.0) for day in range(1, 5)]
    )
    await corrections.save(IndoorCorrection(co2_ppm=-50))

    summary = await summarize_indoor(
        indoor, jst(1, 6), jst(4, 18), zone=TOKYO, record_interval_min=1
    )

    assert summary.co2_ppm is not None
    assert summary.co2_ppm.average == 552.5
    assert (summary.co2_ppm.minimum.value, summary.co2_ppm.maximum.value) == (551, 554)


async def test_saving_the_same_correction_does_not_rebuild_the_daily_stats(
    database: Database, corrections: IndoorCorrectionRepository
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 800, 24.1, 50.2)])
    await corrections.save(IndoorCorrection(-30))
    async with database.write() as conn:
        await conn.execute(update(indoor_daily_stats).values(value_sum=1))

    await corrections.save(IndoorCorrection(-30))

    async with database.read() as conn:
        assert set(await conn.scalars(select(indoor_daily_stats.c.value_sum))) == {1}


async def test_the_correction_is_not_saved_when_the_daily_stats_cannot_be_rebuilt(
    database: Database, corrections: IndoorCorrectionRepository, monkeypatch: pytest.MonkeyPatch
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 800, 24.1, 50.2)])

    async def fail(*_: object) -> None:
        raise RuntimeError("stop")

    monkeypatch.setattr("co2_monitor.repositories.indoor_correction.rebuild_all", fail)
    with pytest.raises(RuntimeError, match="stop"):
        await corrections.save(IndoorCorrection(-30))

    assert await corrections.get() == NONE


async def test_a_later_rebuild_uses_the_correction(
    database: Database, corrections: IndoorCorrectionRepository, indoor: IndoorReadingRepository
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 800, None, None)])
    await corrections.save(IndoorCorrection(co2_ppm=-30))

    assert await DailyStatsRepository(database, ZoneInfo("UTC")).rebuild_if_stale() is True

    days = await indoor.summarize_days(dt.date(2026, 11, 1), dt.date(2026, 11, 2))
    assert days[Metric.CO2].value_sum == 770


@pytest.mark.parametrize(
    "change", [{"id": 2}, {"co2_ppm": 1001}, {"temperature_c": -10.1}, {"humidity_pct": 31}]
)
async def test_invalid_corrections_are_rejected(
    database: Database, change: dict[str, float]
) -> None:
    valid = {"id": 1, "co2_ppm": 0, "temperature_c": 0.0, "humidity_pct": 0}
    with pytest.raises(IntegrityError):
        async with database.write() as conn:
            await conn.execute(insert(indoor_correction).values({**valid, **change}))
    async with database.write() as conn:
        await conn.execute(insert(indoor_correction).values(valid))


async def test_the_stored_rows_do_not_change(
    database: Database, corrections: IndoorCorrectionRepository
) -> None:
    await store(database, [IndoorReading(jst(1, 9), 800, 24.1, 50.2)])
    await corrections.save(IndoorCorrection(-30, -1.2, 4))

    async with database.read() as conn:
        row = (await conn.execute(select(indoor_readings))).one()
        assert await conn.scalar(select(func.count()).select_from(indoor_correction)) == 1
    assert (row.co2_ppm, row.temperature_c, row.humidity_pct) == (800, 24.1, 50.2)
