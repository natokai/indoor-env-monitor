"""時刻の区切り（1時間・1日）ごとの集計（DSN-0028）。

SQLite はタイムゾーンを扱えないので、区切りの始まりと終わりは Python で決め、
その範囲の行を主キー（ts）で読んで集計する。
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import ColumnElement, Row, Subquery, Table, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.models import Bucket
from co2_monitor.schema import UtcDateTime, to_epoch_microseconds

# [始まり, 終わり)
type TimeRange = tuple[dt.datetime, dt.datetime]


@dataclass(frozen=True, slots=True)
class TimeSpan:
    """1つの区切り。label は区切りの始まり、[start, end) はそのうち求める期間に入る部分。"""

    label: dt.datetime
    start: dt.datetime
    end: dt.datetime


def bucket_spans(
    start: dt.datetime, end: dt.datetime, bucket: Bucket, zone: ZoneInfo
) -> list[TimeSpan]:
    """期間 [start, end) を、zone の時刻で1時間か1日ごとに区切る。"""
    local = start.astimezone(zone).replace(tzinfo=None, minute=0, second=0, microsecond=0)
    step = dt.timedelta(hours=1)
    if bucket is Bucket.DAY:
        local = local.replace(hour=0)
        step = dt.timedelta(days=1)

    spans: list[TimeSpan] = []
    label = local.replace(tzinfo=zone).astimezone(dt.UTC)
    while label < end:
        local += step
        following = local.replace(tzinfo=zone).astimezone(dt.UTC)
        if label < following:  # 夏時間の始まりで飛ばされる時刻は、長さが 0 になる
            spans.append(TimeSpan(label, max(label, start), min(following, end)))
        label = following
    return spans


def ranges_table(ranges: Iterable[TimeRange]) -> Subquery:
    """期間の並びを、表（position, start_ts, end_ts）として SQL に渡す。"""
    values = [[to_epoch_microseconds(start), to_epoch_microseconds(end)] for start, end in ranges]
    each = func.json_each(json.dumps(values)).table_valued("key", "value")
    return select(
        each.c.key.label("position"),
        func.json_extract(each.c.value, "$[0]", type_=UtcDateTime).label("start_ts"),
        func.json_extract(each.c.value, "$[1]", type_=UtcDateTime).label("end_ts"),
    ).subquery("ranges")


async def average_by_bucket(
    conn: AsyncConnection,
    table: Table,
    values: Mapping[str, ColumnElement[Any]],
    start: dt.datetime,
    end: dt.datetime,
    bucket: Bucket,
    zone: ZoneInfo,
) -> list[tuple[dt.datetime, Row[Any]]]:
    """期間 [start, end) の values（名前と式）の平均を、区切りごとに返す。

    行のない区切りは返さない。
    """
    ts = table.c.ts
    in_range = (ts >= start, ts < end)
    # 行のある範囲だけを区切る（期間がどれだけ長くても、手間は行の数で決まる）
    first = select(func.min(ts)).where(*in_range).scalar_subquery()
    last = select(func.max(ts)).where(*in_range).scalar_subquery()
    first_ts, last_ts = (await conn.execute(select(first, last))).one()
    if first_ts is None:
        return []

    spans = bucket_spans(first_ts, last_ts + dt.timedelta(microseconds=1), bucket, zone)
    ranges = ranges_table((span.start, span.end) for span in spans)
    rows = await conn.execute(
        select(ranges.c.position, *(func.avg(value).label(name) for name, value in values.items()))
        .join_from(ranges, table, (ts >= ranges.c.start_ts) & (ts < ranges.c.end_ts))
        .group_by(ranges.c.position)
        .order_by(ranges.c.position)
    )
    return [(spans[row.position].label, row) for row in rows]


def round_half_up(value: float | None, digits: int) -> float | None:
    """小数 digits 桁に四捨五入する（合計の誤差が出る15桁より下は、先に落とす）。"""
    if value is None:
        return None
    exponent = Decimal(1).scaleb(-digits)
    return float(Decimal(f"{value:.15g}").quantize(exponent, rounding=ROUND_HALF_UP))
