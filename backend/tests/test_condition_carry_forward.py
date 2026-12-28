"""体調の引き継ぎ（FR-0041。記録のない日を「普通」で登録）と空欄の埋め（FR-0042）のテスト。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from zoneinfo import ZoneInfo

import pytest
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.models import ConditionDetails, ConditionEntry, ConditionLevel, DailyCondition
from co2_monitor.services.condition_carry_forward import (
    ConditionCarryForwarder,
    carry_forward,
    fill_blank_details,
    seconds_until_next_day,
)

TOKYO = ZoneInfo("Asia/Tokyo")
GOOD, NORMAL, BAD = ConditionLevel.GOOD, ConditionLevel.NORMAL, ConditionLevel.BAD


def day(n: int) -> dt.date:
    return dt.date(2020, 1, n)


def entry(
    n: int,
    condition: ConditionLevel,
    *,
    body_temp_c: float | None = None,
    sleep_hours: float | None = None,
    memo: str | None = None,
) -> ConditionEntry:
    return ConditionEntry(
        date=day(n),
        condition=condition,
        body_temp_c=body_temp_c,
        sleep_hours=sleep_hours,
        memo=memo,
    )


def summary(entries: Sequence[ConditionEntry]) -> list[tuple[int, ConditionLevel]]:
    return [(e.date.day, e.condition) for e in entries]


# --- 規則（ConditionEntry.carried_to） --------------------------------------------


@pytest.mark.parametrize("condition", [GOOD, NORMAL, BAD])
def test_every_condition_is_carried_as_normal_with_all_fields(condition: ConditionLevel) -> None:
    source = entry(1, condition, body_temp_c=36.4, sleep_hours=6.5, memo="少し眠い")

    assert source.carried_to(day(2)) == entry(
        2, NORMAL, body_temp_c=36.4, sleep_hours=6.5, memo="少し眠い"
    )


# --- 規則（ConditionEntry.with_blanks_filled・ConditionDetails.updated_by） --------


def test_fills_only_blank_details_and_keeps_the_condition() -> None:
    latest = ConditionDetails(body_temp_c=36.5, sleep_hours=6.5, memo="特になし")

    assert entry(2, GOOD, sleep_hours=8.0).with_blanks_filled(latest) == entry(
        2, GOOD, body_temp_c=36.5, sleep_hours=8.0, memo="特になし"
    )


def test_latest_details_keep_the_last_value_of_each_field() -> None:
    latest = ConditionDetails().updated_by(entry(1, BAD, body_temp_c=37.2, memo="頭痛"))

    assert latest.updated_by(entry(2, NORMAL, sleep_hours=7.0)) == ConditionDetails(
        body_temp_c=37.2, sleep_hours=7.0, memo="頭痛"
    )


# --- 記録のない日の埋め方（carry_forward） -------------------------------------------


def test_fills_a_missing_day_from_the_previous_day() -> None:
    assert summary(carry_forward([entry(1, GOOD), entry(3, BAD)], day(1), day(3))) == [(2, NORMAL)]


def test_keeps_carrying_until_the_next_record() -> None:
    records = [entry(1, GOOD, memo="頭痛"), entry(5, GOOD)]

    carried = carry_forward(records, day(1), day(5))

    assert summary(carried) == [(2, NORMAL), (3, NORMAL), (4, NORMAL)]
    assert {e.memo for e in carried} == {"頭痛"}


def test_fills_the_days_after_a_bad_day_as_normal() -> None:
    records = [entry(1, BAD, body_temp_c=37.4, memo="頭痛"), entry(4, NORMAL)]

    carried = carry_forward(records, day(1), day(5))

    assert carried == [
        entry(2, NORMAL, body_temp_c=37.4, memo="頭痛"),
        entry(3, NORMAL, body_temp_c=37.4, memo="頭痛"),
        entry(5, NORMAL),
    ]


def test_fills_every_gap_in_the_history() -> None:
    records = [entry(1, NORMAL), entry(3, GOOD), entry(6, BAD), entry(8, GOOD)]

    assert summary(carry_forward(records, day(1), day(9))) == [
        (2, NORMAL),
        (4, NORMAL),
        (5, NORMAL),
        (7, NORMAL),
        (9, NORMAL),
    ]


def test_does_not_fill_past_the_last_day_or_before_the_first_record() -> None:
    records = [entry(3, GOOD), entry(10, GOOD)]

    # 10日は through より後なので見ない
    assert summary(carry_forward(records, day(1), day(5))) == [(4, NORMAL), (5, NORMAL)]


def test_nothing_to_fill_when_the_last_day_is_the_first_record() -> None:
    assert carry_forward([entry(5, BAD)], day(1), day(5)) == []


def test_only_the_last_day_is_normal_without_records() -> None:
    # 記録より後の日（through より後）しかなくても、記録がないのと同じ
    assert carry_forward([entry(9, GOOD)], day(1), day(5)) == [entry(5, NORMAL)]
    assert carry_forward([], day(1), day(5)) == [entry(5, NORMAL)]


def test_does_not_fill_days_before_since_but_carries_from_them() -> None:
    records = [entry(1, GOOD, memo="頭痛")]

    # 2日は since より前なので埋めない。3日は1日の記録から引き継ぐ
    assert carry_forward(records, day(3), day(4)) == [
        entry(3, NORMAL, memo="頭痛"),
        entry(4, NORMAL, memo="頭痛"),
    ]


def test_nothing_to_fill_before_since() -> None:
    assert carry_forward([], day(6), day(5)) == []


# --- 空欄の埋め方（fill_blank_details） -------------------------------------------------


def test_fills_blanks_from_the_nearest_earlier_value_of_each_field() -> None:
    # 1/2〜1/4 は空。1/5 の体温は 1/1、睡眠は 1/3 の値（項目ごとに一番近い日）
    records = [
        entry(1, NORMAL, body_temp_c=36.5, sleep_hours=6.5, memo="特になし"),
        entry(2, NORMAL),
        entry(3, BAD, sleep_hours=5.0),
        entry(5, GOOD, memo="元気"),
    ]

    assert fill_blank_details(records, since=day(2), through=day(5)) == [
        entry(2, NORMAL, body_temp_c=36.5, sleep_hours=6.5, memo="特になし"),
        entry(3, BAD, body_temp_c=36.5, sleep_hours=5.0, memo="特になし"),
        entry(5, GOOD, body_temp_c=36.5, sleep_hours=5.0, memo="元気"),
    ]


def test_does_not_change_records_before_since_but_uses_their_values() -> None:
    records = [entry(1, NORMAL, body_temp_c=36.5), entry(2, NORMAL), entry(3, NORMAL)]

    assert fill_blank_details(records, since=day(3), through=day(3)) == [
        entry(3, NORMAL, body_temp_c=36.5)
    ]


def test_does_not_fill_past_through() -> None:
    records = [entry(1, NORMAL, memo="眠い"), entry(2, NORMAL), entry(3, NORMAL)]

    assert fill_blank_details(records, since=day(1), through=day(2)) == [
        entry(2, NORMAL, memo="眠い")
    ]


def test_returns_nothing_when_nothing_changes() -> None:
    records = [
        entry(1, NORMAL),  # 前に値がないので埋まらない
        entry(2, NORMAL, body_temp_c=36.4, sleep_hours=7.0, memo="特になし"),
        entry(3, GOOD, body_temp_c=36.6, sleep_hours=6.0, memo="元気"),
    ]

    assert fill_blank_details(records, since=day(1), through=day(3)) == []


# --- 次に動く時刻 ---------------------------------------------------------------------


def test_seconds_until_the_next_local_midnight() -> None:
    # 日本時間 23:59:30 → 30秒後に0時
    now = dt.datetime(2020, 1, 2, 14, 59, 30, tzinfo=dt.UTC)

    assert seconds_until_next_day(now, TOKYO) == 30


# --- 実行（ConditionCarryForwarder） -------------------------------------------------


class FakeStore:
    def __init__(self, records: Sequence[ConditionEntry], *, failures: int = 0) -> None:
        self.rows = {r.date: r for r in records}
        self.failures = failures
        self.list_calls: list[dt.date] = []

    async def list_until(self, end: dt.date) -> list[DailyCondition]:
        self.list_calls.append(end)
        if len(self.list_calls) <= self.failures:
            raise SQLAlchemyError("database is locked")
        return [
            DailyCondition(
                date=r.date,
                condition=r.condition,
                body_temp_c=r.body_temp_c,
                sleep_hours=r.sleep_hours,
                memo=r.memo,
                updated_at=dt.datetime(2020, 1, 1, tzinfo=dt.UTC),
            )
            for date, r in sorted(self.rows.items())
            if date <= end
        ]

    async def add_missing(self, entries: Sequence[ConditionEntry]) -> int:
        added = [e for e in entries if e.date not in self.rows]
        self.rows.update({e.date: e for e in added})
        return len(added)

    async def fill_blanks(self, entries: Sequence[ConditionEntry]) -> int:
        # DB と同じく、空の項目だけを entries の値で埋める（COALESCE）
        filled = 0
        for e in entries:
            current = self.rows[e.date]
            updated = current.with_blanks_filled(ConditionDetails().updated_by(e))
            if updated != current:
                self.rows[e.date] = updated
                filled += 1
        return filled


def clock_at_jst(n: int, hour: int) -> dt.datetime:
    return dt.datetime(2020, 1, n, hour, tzinfo=TOKYO)


def make_forwarder(
    store: FakeStore, now: dt.datetime, *, since: dt.date = dt.date(2020, 1, 1)
) -> ConditionCarryForwarder:
    return ConditionCarryForwarder(
        store, zone=TOKYO, since=since, retry_interval_s=0, clock=lambda: now
    )


async def test_fills_up_to_today() -> None:
    # 1/1 に記録、1/2 は記録なし。1/3 の0時に 1/2 と 1/3（今日）を「普通」で埋める
    store = FakeStore([entry(1, GOOD, sleep_hours=7.0)])
    forwarder = make_forwarder(store, clock_at_jst(3, 0))

    assert await forwarder.carry_once() == 2
    assert store.list_calls == [day(3)]
    assert store.rows[day(2)] == entry(2, NORMAL, sleep_hours=7.0)
    assert store.rows[day(3)] == entry(3, NORMAL, sleep_hours=7.0)


async def test_today_is_normal_even_after_a_bad_day() -> None:
    store = FakeStore([entry(1, BAD, memo="頭痛")])
    forwarder = make_forwarder(store, clock_at_jst(2, 0))

    assert await forwarder.carry_once() == 1
    assert store.rows[day(2)] == entry(2, NORMAL, memo="頭痛")


async def test_nothing_is_filled_when_today_is_recorded() -> None:
    store = FakeStore([entry(1, GOOD), entry(2, BAD)])
    forwarder = make_forwarder(store, clock_at_jst(2, 23))

    assert await forwarder.carry_once() == 0
    assert store.rows[day(2)] == entry(2, BAD)


async def test_fills_blanks_from_since_through_today() -> None:
    # 1/1 は since より前なので変えない。1/2（今日の前の日）と 1/3（今日）を埋める
    store = FakeStore(
        [
            entry(1, NORMAL, body_temp_c=36.5, memo="特になし"),
            entry(2, GOOD),
            entry(3, NORMAL, memo="眠い"),
        ]
    )
    forwarder = make_forwarder(store, clock_at_jst(3, 18), since=day(2))

    assert await forwarder.fill_once() == 2
    assert store.list_calls == [day(3)]
    assert store.rows[day(2)] == entry(2, GOOD, body_temp_c=36.5, memo="特になし")
    assert store.rows[day(3)] == entry(3, NORMAL, body_temp_c=36.5, memo="眠い")


async def test_does_not_fill_records_before_since() -> None:
    store = FakeStore([entry(1, NORMAL, sleep_hours=7.0), entry(2, NORMAL)])
    forwarder = make_forwarder(store, clock_at_jst(3, 18), since=day(3))

    assert await forwarder.fill_once() == 0
    assert store.rows[day(2)] == entry(2, NORMAL)


class LoopStoppedError(Exception):
    """run_forever の無限ループを、日付の変わり目まで待つところで止める。"""


async def test_retries_after_a_database_error_then_waits_for_the_next_day() -> None:
    sleeps: list[float] = []

    async def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        if len(sleeps) > 2:
            raise LoopStoppedError

    store = FakeStore([entry(1, NORMAL, memo="特になし"), entry(3, GOOD)], failures=2)
    # 日本時間 1/3 18:00 → 次の0時まで6時間
    forwarder = ConditionCarryForwarder(
        store,
        zone=TOKYO,
        since=day(2),
        retry_interval_s=60,
        clock=lambda: clock_at_jst(3, 18),
        sleep=fake_sleep,
    )

    with pytest.raises(LoopStoppedError):
        await forwarder.run_forever()

    assert sleeps == [60, 60, 6 * 3600]
    # 記録のない 1/2 を引き継いで埋め、そのあとで 1/3 の空欄を埋める
    assert store.rows[day(2)] == entry(2, NORMAL, memo="特になし")
    assert store.rows[day(3)] == entry(3, GOOD, memo="特になし")
