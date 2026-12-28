"""推移の「外との差」（DSN-0033）のテスト。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence

import pytest

from co2_monitor.models import (
    Bucket,
    DifferenceSummary,
    IndoorReading,
    OutdoorDifference,
    OutdoorReading,
    ValueAt,
)
from co2_monitor.services.outdoor_difference import compare_with_outdoor

JST = dt.timezone(dt.timedelta(hours=9))


def hour(h: int) -> dt.datetime:
    return dt.datetime(2026, 11, 28, h, tzinfo=JST)


def indoor(h: int, temperature: float | None, humidity: float | None) -> IndoorReading:
    return IndoorReading(ts=hour(h), co2_ppm=600, temperature_c=temperature, humidity_pct=humidity)


def outdoor(h: int, temperature: float | None, humidity: float | None) -> OutdoorReading:
    return OutdoorReading(ts=hour(h), temperature_c=temperature, humidity_pct=humidity)


START, END = hour(0), hour(12)


def compare(
    inside: Sequence[IndoorReading],
    outside: Sequence[OutdoorReading],
    start: dt.datetime = START,
    end: dt.datetime = END,
    bucket: Bucket = Bucket.HOUR,
) -> OutdoorDifference:
    return compare_with_outdoor(inside, outside, start=start, end=end, bucket=bucket)


def test_compares_only_buckets_that_both_have() -> None:
    result = compare(
        [indoor(0, 20.0, 50.0), indoor(1, 21.0, 52.0), indoor(2, 22.0, 54.0)],
        # 0時の外の値はない（抜け）。3時は室内がない
        [outdoor(1, 11.0, 80.0), outdoor(2, 10.0, 70.0), outdoor(3, 9.0, 60.0)],
    )

    assert result.temperature_c == DifferenceSummary(
        average=11.0,
        maximum=ValueAt(value=12.0, ts=hour(2)),
        minimum=ValueAt(value=10.0, ts=hour(1)),
        buckets=2,
        minutes=120,
    )
    assert result.humidity_pct == DifferenceSummary(
        average=-22.0,
        maximum=ValueAt(value=-16.0, ts=hour(2)),
        minimum=ValueAt(value=-28.0, ts=hour(1)),
        buckets=2,
        minutes=120,
    )


def test_each_metric_uses_its_own_values() -> None:
    # 外の湿度だけ空の区切りは、温度だけで比べる
    result = compare(
        [indoor(0, 20.0, 50.0), indoor(1, 21.0, None)],
        [outdoor(0, 10.0, None), outdoor(1, 11.0, 60.0)],
    )

    assert result.temperature_c is not None
    assert result.temperature_c.buckets == 2
    assert result.humidity_pct is None


def test_same_difference_picks_the_first_bucket() -> None:
    result = compare(
        [indoor(2, 21.0, None), indoor(0, 21.0, None), indoor(1, 21.0, None)],  # 並び順に頼らない
        [outdoor(0, 11.0, None), outdoor(1, 11.0, None), outdoor(2, 11.0, None)],
    )

    assert result.temperature_c is not None
    assert result.temperature_c.maximum.ts == hour(0)
    assert result.temperature_c.minimum.ts == hour(0)


def test_matches_the_same_instant_in_another_time_zone() -> None:
    inside = IndoorReading(ts=hour(9), co2_ppm=None, temperature_c=20.0, humidity_pct=None)
    outside = OutdoorReading(
        ts=dt.datetime(2026, 11, 28, 0, tzinfo=dt.UTC), temperature_c=5.0, humidity_pct=None
    )

    result = compare([inside], [outside])

    assert result.temperature_c is not None
    assert result.temperature_c.average == 15.0


def test_without_outdoor_values() -> None:
    result = compare([indoor(0, 20.0, 50.0)], [])

    assert result.temperature_c is None
    assert result.humidity_pct is None


@pytest.mark.parametrize("hours", [24, 7 * 24, 30 * 24])
def test_the_compared_time_is_not_longer_than_the_period(hours: int) -> None:
    # 期間の両端は、1時間の途中になる（4:39 から 4:39 までなど）。
    # 区切りの数は、期間の時間より1つ多い
    start = hour(4) + dt.timedelta(minutes=39)
    times = [hour(4) + dt.timedelta(hours=n) for n in range(hours + 1)]

    result = compare(
        [IndoorReading(ts=ts, co2_ppm=None, temperature_c=20, humidity_pct=None) for ts in times],
        [OutdoorReading(ts=ts, temperature_c=10, humidity_pct=None) for ts in times],
        start,
        start + dt.timedelta(hours=hours),
    )

    assert result.temperature_c is not None
    assert result.temperature_c.buckets == hours + 1
    assert result.temperature_c.minutes == hours * 60


def test_missing_hours_are_not_counted_as_compared() -> None:
    start = hour(0) + dt.timedelta(minutes=30)
    result = compare(
        [indoor(0, 20.0, None), indoor(1, 20.0, None), indoor(2, 20.0, None)],
        [outdoor(0, 10.0, None), outdoor(2, 10.0, None)],
        start,
        hour(2) + dt.timedelta(minutes=15),
    )

    assert result.temperature_c is not None
    assert result.temperature_c.minutes == 30 + 15


def test_daily_buckets_count_only_the_part_in_the_period() -> None:
    result = compare(
        [indoor(0, 20.0, None)], [outdoor(0, 10.0, None)], hour(0), hour(6), Bucket.DAY
    )

    assert result.temperature_c is not None
    assert result.temperature_c.minutes == 6 * 60
