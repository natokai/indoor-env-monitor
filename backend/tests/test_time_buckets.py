"""時刻の区切り（1時間・1日。DSN-0028）と、平均の丸め方のテスト。"""

from __future__ import annotations

import datetime as dt
from itertools import pairwise
from zoneinfo import ZoneInfo

import pytest

from co2_monitor.models import Bucket
from co2_monitor.repositories.time_buckets import TimeSpan, bucket_spans, round_half_up

TOKYO = ZoneInfo("Asia/Tokyo")
NEW_YORK = ZoneInfo("America/New_York")
KOLKATA = ZoneInfo("Asia/Kolkata")


def utc(month: int, day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, month, day, hour, minute, tzinfo=dt.UTC)


def test_hours_are_clipped_to_the_range_but_keep_their_label() -> None:
    spans = bucket_spans(utc(11, 3, 0, 20), utc(11, 3, 2, 10), Bucket.HOUR, TOKYO)

    assert spans == [
        TimeSpan(label=utc(11, 3, 0), start=utc(11, 3, 0, 20), end=utc(11, 3, 1)),
        TimeSpan(label=utc(11, 3, 1), start=utc(11, 3, 1), end=utc(11, 3, 2)),
        TimeSpan(label=utc(11, 3, 2), start=utc(11, 3, 2), end=utc(11, 3, 2, 10)),
    ]


def test_days_start_at_midnight_of_the_display_time_zone() -> None:
    spans = bucket_spans(utc(11, 2, 15), utc(11, 4, 15), Bucket.DAY, TOKYO)

    assert [(s.label, s.start, s.end) for s in spans] == [
        (utc(11, 2, 15), utc(11, 2, 15), utc(11, 3, 15)),
        (utc(11, 3, 15), utc(11, 3, 15), utc(11, 4, 15)),
    ]


def test_hours_follow_a_zone_with_a_half_hour_offset() -> None:
    spans = bucket_spans(utc(11, 3, 0), utc(11, 3, 1), Bucket.HOUR, KOLKATA)

    assert [s.label for s in spans] == [utc(11, 2, 23, 30), utc(11, 3, 0, 30)]


@pytest.mark.parametrize(
    ("start", "end", "days"),
    [
        (utc(3, 8, 5), utc(3, 9, 4), [23]),  # 夏時間が始まる日は23時間
        (utc(11, 1, 4), utc(11, 2, 5), [25]),  # 夏時間が終わる日は25時間
    ],
)
def test_days_follow_daylight_saving_time(
    start: dt.datetime, end: dt.datetime, days: list[int]
) -> None:
    spans = bucket_spans(start, end, Bucket.DAY, NEW_YORK)

    assert [(s.end - s.start) / dt.timedelta(hours=1) for s in spans] == days


@pytest.mark.parametrize(("month", "day"), [(3, 8), (11, 1)])
def test_hours_cover_a_daylight_saving_change_without_gaps_or_overlaps(
    month: int, day: int
) -> None:
    start, end = utc(month, day, 4), utc(month, day, 12)

    spans = bucket_spans(start, end, Bucket.HOUR, NEW_YORK)

    assert spans[0].start == start
    assert spans[-1].end == end
    assert all(a.end == b.start for a, b in pairwise(spans))
    assert all(s.start < s.end for s in spans)


@pytest.mark.parametrize(
    ("value", "digits", "expected"),
    [
        (22.25, 1, 22.3),
        (22.45, 1, 22.5),  # 2進数では 22.45 より少し小さいが、10進数の値として丸める
        (22.249999999999996, 1, 22.3),  # 合計の誤差（15桁より下）は無視する
        (22.2499, 1, 22.2),
        (-0.25, 1, -0.3),
        (600.5, 0, 601.0),
        (601.5, 0, 602.0),
        (None, 1, None),
    ],
)
def test_round_half_up(value: float | None, digits: int, expected: float | None) -> None:
    assert round_half_up(value, digits) == expected
