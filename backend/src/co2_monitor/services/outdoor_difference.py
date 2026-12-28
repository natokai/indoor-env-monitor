"""推移の「外との差」（DSN-0033）：室内と外の値を同じ区切りどうしで比べる。

区切り（1時間・1日）ごとの平均は、グラフの点と同じもの
（/api/indoor・/api/weather の bucket）を使う。
室内と外の両方に値がある区切りだけで「室内 − 外」をとる。
比べた時間は、期間の両端の区切りを、期間に入っている分だけ数える。
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable, Mapping, Sequence
from typing import Final

from co2_monitor.models import (
    Bucket,
    DifferenceSummary,
    IndoorReading,
    OutdoorDifference,
    OutdoorReading,
    ValueAt,
)

_BUCKET_LENGTHS: Final[Mapping[Bucket, dt.timedelta]] = {
    Bucket.HOUR: dt.timedelta(hours=1),
    Bucket.DAY: dt.timedelta(days=1),
}
_MINUTE: Final = dt.timedelta(minutes=1)


def _summarize(
    indoor: Sequence[IndoorReading],
    outdoor_by_ts: Mapping[dt.datetime, OutdoorReading],
    indoor_value: Callable[[IndoorReading], float | None],
    outdoor_value: Callable[[OutdoorReading], float | None],
    covered: Callable[[dt.datetime], dt.timedelta],
) -> DifferenceSummary | None:
    differences: list[ValueAt] = []
    for reading in sorted(indoor, key=lambda r: r.ts):
        inside = indoor_value(reading)
        match = outdoor_by_ts.get(reading.ts)
        outside = outdoor_value(match) if match else None
        if inside is not None and outside is not None:
            differences.append(ValueAt(value=inside - outside, ts=reading.ts))
    if not differences:
        return None
    # 時刻順に並んでいるので、max・min は同じ差なら最初の区切りを返す
    return DifferenceSummary(
        average=sum(d.value for d in differences) / len(differences),
        maximum=max(differences, key=lambda d: d.value),
        minimum=min(differences, key=lambda d: d.value),
        buckets=len(differences),
        minutes=round(sum((covered(d.ts) for d in differences), dt.timedelta()) / _MINUTE),
    )


def compare_with_outdoor(
    indoor: Sequence[IndoorReading],
    outdoor: Sequence[OutdoorReading],
    *,
    start: dt.datetime,
    end: dt.datetime,
    bucket: Bucket,
) -> OutdoorDifference:
    """期間 [start, end) の、同じ区切り（開始時刻が同じ点）どうしの「室内 − 外」をまとめる。"""
    length = _BUCKET_LENGTHS[bucket]

    def covered(ts: dt.datetime) -> dt.timedelta:
        return min(ts + length, end) - max(ts, start)

    outdoor_by_ts = {reading.ts: reading for reading in outdoor}
    return OutdoorDifference(
        temperature_c=_summarize(
            indoor, outdoor_by_ts, lambda r: r.temperature_c, lambda r: r.temperature_c, covered
        ),
        humidity_pct=_summarize(
            indoor, outdoor_by_ts, lambda r: r.humidity_pct, lambda r: r.humidity_pct, covered
        ),
    )
