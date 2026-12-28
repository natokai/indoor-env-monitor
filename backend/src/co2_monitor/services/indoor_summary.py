"""推移の数値（DSN-0032）：期間の平均・最高・最低・快適な範囲を外れた時間を求める。

期間のうち丸1日の部分は日ごとの集計（indoor_daily_stats）から、端の半端な時間は生データから求めて
合算する。どの長さの期間でも、生データをすべて読んだときと同じ値になる。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from typing import Protocol
from zoneinfo import ZoneInfo

from co2_monitor.models import IndoorSummary, Metric, MetricAggregate, MetricSummary


class IndoorAggregateSource(Protocol):
    """集計の読み出し先（repositories.IndoorReadingRepository）。"""

    async def summarize_range(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[Metric, MetricAggregate]: ...

    async def summarize_days(
        self, start_day: dt.date, end_day: dt.date
    ) -> dict[Metric, MetricAggregate]: ...


@dataclass(frozen=True, slots=True)
class RangeSplit:
    """期間を、丸1日の部分（日 [first_day, end_day)）と端の部分に分けたもの。"""

    full_days: tuple[dt.date, dt.date] | None
    edges: tuple[tuple[dt.datetime, dt.datetime], ...]


def _day_start(day: dt.date, zone: ZoneInfo) -> dt.datetime:
    return dt.datetime.combine(day, dt.time(), tzinfo=zone)


def split_by_days(start: dt.datetime, end: dt.datetime, zone: ZoneInfo) -> RangeSplit:
    """[start, end) を、zone の0時で区切った丸1日の部分と、その前後の半端な部分に分ける。"""
    first_day = start.astimezone(zone).date()
    if _day_start(first_day, zone) < start:
        first_day += dt.timedelta(days=1)
    end_day = end.astimezone(zone).date()  # この日の0時は end 以前
    if first_day >= end_day:
        return RangeSplit(full_days=None, edges=((start, end),))

    edges: list[tuple[dt.datetime, dt.datetime]] = []
    full_start = _day_start(first_day, zone)
    full_end = _day_start(end_day, zone)
    if start < full_start:
        edges.append((start, full_start))
    if full_end < end:
        edges.append((full_end, end))
    return RangeSplit(full_days=(first_day, end_day), edges=tuple(edges))


def merge_aggregates(
    parts: Iterable[Mapping[Metric, MetricAggregate]],
) -> dict[Metric, MetricAggregate]:
    """区間ごとの集計を項目ごとに合算する。"""
    merged: dict[Metric, MetricAggregate] = {}
    for part in parts:
        for metric, aggregate in part.items():
            previous = merged.get(metric)
            merged[metric] = aggregate if previous is None else previous.merge(aggregate)
    return merged


def _summary_of(
    merged: Mapping[Metric, MetricAggregate], metric: Metric, record_interval_min: int
) -> MetricSummary | None:
    aggregate = merged.get(metric)
    return aggregate.to_summary(record_interval_min) if aggregate else None


async def summarize_indoor(
    source: IndoorAggregateSource,
    start: dt.datetime,
    end: dt.datetime,
    *,
    zone: ZoneInfo,
    record_interval_min: int,
) -> IndoorSummary:
    """期間 [start, end) の室内値の数値。"""
    split = split_by_days(start, end, zone)
    parts = [await source.summarize_range(*edge) for edge in split.edges]
    if split.full_days is not None:
        parts.append(await source.summarize_days(*split.full_days))
    merged = merge_aggregates(parts)
    return IndoorSummary(
        co2_ppm=_summary_of(merged, Metric.CO2, record_interval_min),
        temperature_c=_summary_of(merged, Metric.TEMPERATURE, record_interval_min),
        humidity_pct=_summary_of(merged, Metric.HUMIDITY, record_interval_min),
    )
