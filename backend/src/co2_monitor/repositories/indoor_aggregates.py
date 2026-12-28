"""補正した室内の値の、項目ごとの集計（件数・合計・最小・最大・快適な範囲を外れた数）。"""

from __future__ import annotations

from collections.abc import Sequence

from sqlalchemy import ColumnElement, Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.models import (
    ComfortRange,
    ComfortRanges,
    IndoorCorrection,
    Metric,
    MetricAggregate,
    ValueAt,
)
from co2_monitor.repositories.corrected_readings import corrected_value, load_correction
from co2_monitor.repositories.time_buckets import TimeRange, ranges_table
from co2_monitor.schema import comfort_ranges, indoor_readings


async def load_comfort_ranges(conn: AsyncConnection) -> ComfortRanges:
    """保存してある基準値（FR-0065）。まだ設定していなければ、既定の値。"""
    row = (await conn.execute(select(comfort_ranges))).one_or_none()
    if row is None:
        return ComfortRanges()
    return ComfortRanges(
        co2_max_ppm=row.co2_max_ppm,
        temperature_min_c=row.temperature_min_c,
        temperature_max_c=row.temperature_max_c,
        humidity_min_pct=row.humidity_min_pct,
        humidity_max_pct=row.humidity_max_pct,
    )


def _aggregate_query(
    metric: Metric,
    ranges: Sequence[TimeRange],
    comfort: ComfortRange,
    correction: IndoorCorrection,
) -> Select[tuple[int, int, float, float, float, int]]:
    spans = ranges_table(ranges)
    ts = indoor_readings.c.ts
    value = corrected_value(metric, correction)
    in_span = and_(ts >= spans.c.start_ts, ts < spans.c.end_ts)
    out_of_range: list[ColumnElement[bool]] = [value > comfort.maximum]
    if comfort.minimum is not None:
        out_of_range.append(value < comfort.minimum)
    totals = (
        select(
            spans.c.position,
            spans.c.start_ts,
            spans.c.end_ts,
            func.count().label("samples"),
            func.sum(value).label("value_sum"),
            func.min(value).label("min_value"),
            func.max(value).label("max_value"),
            func.count().filter(or_(*out_of_range)).label("out_of_range"),
        )
        .join_from(spans, indoor_readings, in_span)
        .where(value.is_not(None))
        .group_by(spans.c.position)
        .subquery("totals")
    )
    in_total = and_(ts >= totals.c.start_ts, ts < totals.c.end_ts)
    # 同じ値なら最初に記録した時刻
    min_ts = select(func.min(ts)).where(in_total, value == totals.c.min_value)
    max_ts = select(func.min(ts)).where(in_total, value == totals.c.max_value)
    return select(
        totals.c.position,
        totals.c.samples,
        totals.c.value_sum,
        totals.c.min_value,
        min_ts.scalar_subquery().label("min_ts"),
        totals.c.max_value,
        max_ts.scalar_subquery().label("max_ts"),
        totals.c.out_of_range,
    )


async def aggregate_readings(
    conn: AsyncConnection, ranges: Sequence[TimeRange]
) -> list[dict[Metric, MetricAggregate]]:
    """期間ごとの集計を、ranges と同じ順に返す（値のない項目は含めない）。"""
    results: list[dict[Metric, MetricAggregate]] = [{} for _ in ranges]
    correction = await load_correction(conn)
    comfort = await load_comfort_ranges(conn)
    for metric in Metric:
        rows = await conn.execute(_aggregate_query(metric, ranges, comfort.of(metric), correction))
        for row in rows:
            results[row.position][metric] = MetricAggregate(
                samples=row.samples,
                value_sum=float(row.value_sum),
                minimum=ValueAt(value=float(row.min_value), ts=row.min_ts),
                maximum=ValueAt(value=float(row.max_value), ts=row.max_ts),
                out_of_range=row.out_of_range,
            )
    return results
