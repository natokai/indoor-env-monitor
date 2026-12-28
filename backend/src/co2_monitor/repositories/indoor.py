"""indoor_readings（室内の値）と indoor_daily_stats（日ごとの集計）の読み出し。

測ったままの値を返す get_latest_measured のほかは、補正（FR-0063）を足した値を返す。
書き込みは device_import.py、日ごとの集計の作成は indoor_daily_stats.py で行う。
"""

from __future__ import annotations

import datetime as dt
from typing import Any, Final
from zoneinfo import ZoneInfo

from sqlalchemy import Row, Select, func, select

from co2_monitor.database import Database
from co2_monitor.models import (
    Bucket,
    IndoorCorrection,
    IndoorReading,
    Metric,
    MetricAggregate,
    ValueAt,
)
from co2_monitor.repositories.corrected_readings import corrected_value, load_correction
from co2_monitor.repositories.indoor_aggregates import aggregate_readings
from co2_monitor.repositories.time_buckets import average_by_bucket, round_half_up
from co2_monitor.schema import indoor_daily_stats, indoor_readings

_ONE_DAY: Final = dt.timedelta(days=1)

_AS_MEASURED: Final = IndoorCorrection()


def _select_readings(correction: IndoorCorrection) -> Select[Any]:
    values = (corrected_value(metric, correction).label(metric.value) for metric in Metric)
    return select(indoor_readings.c.ts, *values)


def _select_latest(correction: IndoorCorrection) -> Select[Any]:
    return _select_readings(correction).order_by(indoor_readings.c.ts.desc()).limit(1)


def _to_reading(row: Row[Any]) -> IndoorReading:
    return IndoorReading(
        ts=row.ts,
        co2_ppm=row.co2_ppm,
        temperature_c=row.temperature_c,
        humidity_pct=row.humidity_pct,
    )


def _to_average(ts: dt.datetime, row: Row[Any]) -> IndoorReading:
    """区切りごとの平均の1点。CO2 は整数、温度・湿度は小数1桁にする。"""
    co2 = round_half_up(row.co2_ppm, 0)
    return IndoorReading(
        ts=ts,
        co2_ppm=int(co2) if co2 is not None else None,
        temperature_c=round_half_up(row.temperature_c, 1),
        humidity_pct=round_half_up(row.humidity_pct, 1),
    )


def _to_aggregate(row: Row[Any]) -> MetricAggregate:
    return MetricAggregate(
        samples=row.samples,
        value_sum=row.value_sum,
        minimum=ValueAt(value=row.min_value, ts=row.min_ts),
        maximum=ValueAt(value=row.max_value, ts=row.max_ts),
        out_of_range=row.out_of_range,
    )


class IndoorReadingRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def get_latest(self) -> IndoorReading | None:
        async with self._database.read() as conn:
            query = _select_latest(await load_correction(conn))
            row = (await conn.execute(query)).one_or_none()
        return _to_reading(row) if row else None

    async def get_latest_measured(self) -> IndoorReading | None:
        """端末が測ったままの最新の値（補正を決めるときに使う）。"""
        async with self._database.read() as conn:
            row = (await conn.execute(_select_latest(_AS_MEASURED))).one_or_none()
        return _to_reading(row) if row else None

    async def list_series(
        self, start: dt.datetime, end: dt.datetime, bucket: Bucket
    ) -> list[IndoorReading]:
        """期間 [start, end) の推移。bucket が raw 以外なら平均を返す（FR-0051）。

        1d は日ごとの集計から、start・end を含む日を返す（区切りは日単位）。
        """
        match bucket:
            case Bucket.RAW:
                return await self._list_raw(start, end)
            case Bucket.HOUR:
                return await self._list_hourly(start, end)
            case Bucket.DAY:
                last_day = self._local_date(end - dt.timedelta(microseconds=1))
                return await self._list_daily(self._local_date(start), last_day)

    async def _list_raw(self, start: dt.datetime, end: dt.datetime) -> list[IndoorReading]:
        ts = indoor_readings.c.ts
        async with self._database.read() as conn:
            readings = _select_readings(await load_correction(conn))
            query = readings.where(ts >= start, ts < end).order_by(ts)
            return [_to_reading(row) for row in await conn.execute(query)]

    async def _list_hourly(self, start: dt.datetime, end: dt.datetime) -> list[IndoorReading]:
        async with self._database.read() as conn:
            correction = await load_correction(conn)
            values = {metric.value: corrected_value(metric, correction) for metric in Metric}
            averages = await average_by_bucket(
                conn, indoor_readings, values, start, end, Bucket.HOUR, self._zone
            )
        return [_to_average(ts, row) for ts, row in averages]

    async def _list_daily(self, first_day: dt.date, last_day: dt.date) -> list[IndoorReading]:
        stats = indoor_daily_stats.c
        average = stats.value_sum / stats.samples
        # 1日と1項目の組は1行なので、max はその1つの値を取り出すだけ
        query = (
            select(
                stats.day,
                *(func.max(average).filter(stats.metric == m.value).label(m.value) for m in Metric),
            )
            .where(stats.day.between(first_day, last_day))
            .group_by(stats.day)
            .order_by(stats.day)
        )
        async with self._database.read() as conn:
            return [
                _to_average(dt.datetime.combine(row.day, dt.time(), tzinfo=self._zone), row)
                for row in await conn.execute(query)
            ]

    async def summarize_range(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[Metric, MetricAggregate]:
        """期間 [start, end) の記録ごとの値の集計（値のない項目は含めない）。"""
        async with self._database.read() as conn:
            [aggregates] = await aggregate_readings(conn, [(start, end)])
        return aggregates

    async def summarize_days(
        self, start_day: dt.date, end_day: dt.date
    ) -> dict[Metric, MetricAggregate]:
        """日 [start_day, end_day) の日ごとの集計の合算（値のない項目は含めない）。"""
        stats = indoor_daily_stats.c
        query = (
            select(indoor_daily_stats)
            .where(stats.day >= start_day, stats.day < end_day)
            .order_by(stats.day)
        )
        merged: dict[Metric, MetricAggregate] = {}
        async with self._database.read() as conn:
            for row in await conn.execute(query):
                metric = Metric(row.metric)
                aggregate = _to_aggregate(row)
                previous = merged.get(metric)
                merged[metric] = previous.merge(aggregate) if previous else aggregate
        return merged

    def _local_date(self, value: dt.datetime) -> dt.date:
        return value.astimezone(self._zone).date()
