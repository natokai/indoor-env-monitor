"""日ごとの集計表（indoor_daily_stats）を作る・更新する（DSN-0029）。読み出しは indoor.py で行う。

取り込み（device_import.py）は、取り込んだ日だけを
同じトランザクションの中で refresh_days で計算し直す。
起動時は DailyStatsRepository.rebuild_if_stale で、
前提（快適な範囲・タイムゾーン）が変わっていれば全部を作り直す（初めて使うときの集計も同じ）。
測定値の補正（FR-0064）と基準値（FR-0066）を変えたときも、
indoor_correction.py と comfort_ranges.py が rebuild_all で全部を作り直す。
どれも書き込みのトランザクション（Database.write）の中で行うので、同時には動かない。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Collection
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, insert, select
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.database import Database
from co2_monitor.models import Metric
from co2_monitor.repositories.indoor_aggregates import aggregate_readings, load_comfort_ranges
from co2_monitor.schema import indoor_daily_stats, indoor_daily_stats_basis, indoor_readings

_ONE_DAY = dt.timedelta(days=1)


def _day_start(day: dt.date, zone: ZoneInfo) -> dt.datetime:
    """その日の始まり（zone の0時）。"""
    return dt.datetime.combine(day, dt.time(), tzinfo=zone)


async def _current_basis(conn: AsyncConnection, zone: ZoneInfo) -> dict[str, Any]:
    """集計の前提（快適な範囲と、1日の区切りに使うタイムゾーン）。保存して、次の起動時に比べる。"""
    comfort = await load_comfort_ranges(conn)
    return {
        "time_zone": zone.key,
        "comfort_ranges": {
            metric.value: {"min": comfort.of(metric).minimum, "max": comfort.of(metric).maximum}
            for metric in Metric
        },
    }


async def refresh_days(conn: AsyncConnection, days: Collection[dt.date], zone: ZoneInfo) -> None:
    """指定した日の集計を indoor_readings から計算し直す。呼ぶ側のトランザクションの中で使う。"""
    if not days:
        return
    ordered = sorted(days)
    ranges = [(_day_start(day, zone), _day_start(day + _ONE_DAY, zone)) for day in ordered]
    aggregates = await aggregate_readings(conn, ranges)
    rows = [
        {
            "day": day,
            "metric": metric.value,
            "samples": aggregate.samples,
            "value_sum": aggregate.value_sum,
            "min_value": aggregate.minimum.value,
            "min_ts": aggregate.minimum.ts,
            "max_value": aggregate.maximum.value,
            "max_ts": aggregate.maximum.ts,
            "out_of_range": aggregate.out_of_range,
        }
        for day, by_metric in zip(ordered, aggregates, strict=True)
        for metric, aggregate in by_metric.items()
    ]
    await conn.execute(delete(indoor_daily_stats).where(indoor_daily_stats.c.day.in_(ordered)))
    if rows:
        await conn.execute(insert(indoor_daily_stats), rows)


async def _recorded_days(conn: AsyncConnection, zone: ZoneInfo) -> list[dt.date]:
    """最初の記録の日から最後の記録の日まで（記録のない日も含む）。"""
    ts = indoor_readings.c.ts
    first = await conn.scalar(select(func.min(ts)))
    last = await conn.scalar(select(func.max(ts)))
    if first is None or last is None:
        return []
    first_day = first.astimezone(zone).date()
    last_day = last.astimezone(zone).date()
    return [first_day + n * _ONE_DAY for n in range((last_day - first_day).days + 1)]


async def rebuild_all(conn: AsyncConnection, zone: ZoneInfo) -> None:
    """全部の日の集計を作り直し、その前提を残す。呼ぶ側のトランザクションの中で使う。"""
    await conn.execute(delete(indoor_daily_stats))
    await refresh_days(conn, await _recorded_days(conn, zone), zone)
    await conn.execute(delete(indoor_daily_stats_basis))
    await conn.execute(
        insert(indoor_daily_stats_basis).values(
            id=1, basis=await _current_basis(conn, zone), built_at=dt.datetime.now(dt.UTC)
        )
    )


class DailyStatsRepository:
    def __init__(self, database: Database, zone: ZoneInfo) -> None:
        self._database = database
        self._zone = zone

    async def rebuild_if_stale(self) -> bool:
        """前提が保存されているものと違えば（まだなければ）全部を作り直す。作り直したら True。"""
        async with self._database.write() as conn:
            saved = await conn.scalar(select(indoor_daily_stats_basis.c.basis))
            if saved == await _current_basis(conn, self._zone):
                return False
            await rebuild_all(conn, self._zone)
        return True
