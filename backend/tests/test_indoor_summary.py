"""推移の数値（DSN-0032）の求め方のテスト：期間の分け方・合算・最高と最低の時刻・快適な範囲。"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from co2_monitor.models import Metric, MetricAggregate, ValueAt
from co2_monitor.services.indoor_summary import (
    RangeSplit,
    merge_aggregates,
    split_by_days,
    summarize_indoor,
)

TOKYO = ZoneInfo("Asia/Tokyo")


def jst(day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=TOKYO)


def nov(day: int) -> dt.date:
    return dt.date(2026, 11, day)


def aggregate(
    samples: int,
    value_sum: float,
    minimum: tuple[float, dt.datetime],
    maximum: tuple[float, dt.datetime],
    out_of_range: int = 0,
) -> MetricAggregate:
    return MetricAggregate(
        samples=samples,
        value_sum=value_sum,
        minimum=ValueAt(*minimum),
        maximum=ValueAt(*maximum),
        out_of_range=out_of_range,
    )


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        # 0時から0時まで：丸1日だけ
        (jst(1), jst(4), RangeSplit(full_days=(nov(1), nov(4)), edges=())),
        # 前後に半端な時間
        (
            jst(1, 12),
            jst(4, 9, 30),
            RangeSplit(
                full_days=(nov(2), nov(4)),
                edges=((jst(1, 12), jst(2)), (jst(4), jst(4, 9, 30))),
            ),
        ),
        # 1日に満たない（日をまたぐ）
        (jst(1, 12), jst(2, 6), RangeSplit(full_days=None, edges=((jst(1, 12), jst(2, 6)),))),
        # 同じ日の中
        (jst(1, 1), jst(1, 2), RangeSplit(full_days=None, edges=((jst(1, 1), jst(1, 2)),))),
    ],
)
def test_split_by_days(start: dt.datetime, end: dt.datetime, expected: RangeSplit) -> None:
    assert split_by_days(start, end, TOKYO) == expected


def test_split_by_days_uses_the_display_time_zone_for_utc_input() -> None:
    # 2026-11-01T15:00Z は日本時間の 11/2 0時
    start = dt.datetime(2026, 11, 1, 15, tzinfo=dt.UTC)
    end = dt.datetime(2026, 11, 2, 15, tzinfo=dt.UTC)

    assert split_by_days(start, end, TOKYO) == RangeSplit(full_days=(nov(2), nov(3)), edges=())


def test_merge_keeps_extremes_and_sums_counts() -> None:
    a = aggregate(10, 9_000, (700, jst(1, 3)), (1_200, jst(1, 22)), out_of_range=4)
    b = aggregate(5, 5_500, (650, jst(2, 4)), (1_150, jst(2, 21)), out_of_range=1)

    merged = merge_aggregates([{Metric.CO2: a}, {Metric.CO2: b}, {}])

    assert merged == {
        Metric.CO2: aggregate(15, 14_500, (650, jst(2, 4)), (1_200, jst(1, 22)), out_of_range=5)
    }


def test_merge_keeps_the_earliest_time_for_equal_values() -> None:
    later = aggregate(1, 20, (20, jst(3)), (20, jst(3)))
    earlier = aggregate(1, 20, (20, jst(2)), (20, jst(2)))

    merged = merge_aggregates([{Metric.TEMPERATURE: later}, {Metric.TEMPERATURE: earlier}])

    assert merged[Metric.TEMPERATURE].minimum.ts == jst(2)
    assert merged[Metric.TEMPERATURE].maximum.ts == jst(2)


class FakeSource:
    def __init__(self) -> None:
        self.range_calls: list[tuple[dt.datetime, dt.datetime]] = []
        self.day_calls: list[tuple[dt.date, dt.date]] = []

    async def summarize_range(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[Metric, MetricAggregate]:
        self.range_calls.append((start, end))
        return {Metric.HUMIDITY: aggregate(2, 150, (70, start), (80, start), out_of_range=1)}

    async def summarize_days(
        self, start_day: dt.date, end_day: dt.date
    ) -> dict[Metric, MetricAggregate]:
        self.day_calls.append((start_day, end_day))
        return {Metric.HUMIDITY: aggregate(4, 200, (40, jst(5)), (60, jst(5)))}


async def test_summarize_indoor_combines_days_and_edges() -> None:
    source = FakeSource()

    summary = await summarize_indoor(
        source, jst(4, 18), jst(6, 6), zone=TOKYO, record_interval_min=1
    )

    assert source.day_calls == [(nov(5), nov(6))]
    assert source.range_calls == [(jst(4, 18), jst(5)), (jst(6), jst(6, 6))]
    assert summary.co2_ppm is None
    assert summary.temperature_c is None
    humidity = summary.humidity_pct
    assert humidity is not None
    assert humidity.average == pytest.approx((150 * 2 + 200) / 8)
    assert humidity.minimum == ValueAt(40, jst(5))
    assert humidity.maximum == ValueAt(80, jst(4, 18))  # 同じ 80 なら早い方
    assert humidity.out_of_range_minutes == 2
