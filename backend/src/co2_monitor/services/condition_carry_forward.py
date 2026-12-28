"""体調の引き継ぎ（FR-0041）と空欄の埋め（FR-0042）。

設定（CONDITION_AUTO_FILL_SINCE）で始める日を決めたときだけ動かす。その日より前の日は変えない。

FR-0041：記録のない日を「普通」で登録する。起動したときと、日付が変わるたび（表示用のタイムゾーンの
0時）に、今日までの記録のない日を埋める（今日は「普通」が登録された状態で始まり、利用者が直せる）。
体調は前の日に関係なく「普通」、体温・睡眠時間・メモは前の日の記録から引き継ぐ。記録のない日が
続くときは、引き継いだ記録をさらに次の日へ引き継ぐ。記録が1件もなければ今日だけを「普通」で
登録する。埋めたあとで元の日を直しても、埋めた日は作り直さない。

FR-0042：FR-0041 のあとに、始める日から今日までの記録の空の体温・
睡眠時間・メモを、項目ごとに、それより前で値のある一番近い日の値で埋める（保存したときにも
api.routes.conditions で埋める）。

DB に書けなければ（ほかの書き込みが長く続いたときなど）、間隔をあけて成功するまでやり直す。
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import Awaitable, Callable, Sequence
from typing import Protocol
from zoneinfo import ZoneInfo

from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.models import ConditionDetails, ConditionEntry, ConditionLevel, DailyCondition

logger = logging.getLogger(__name__)

_ONE_DAY = dt.timedelta(days=1)


class ConditionStore(Protocol):
    """体調記録の保存先（repositories.ConditionRepository）。"""

    async def list_until(self, end: dt.date) -> list[DailyCondition]: ...

    async def add_missing(self, entries: Sequence[ConditionEntry]) -> int: ...

    async def fill_blanks(self, entries: Sequence[ConditionEntry]) -> int: ...


def carry_forward(
    records: Sequence[ConditionEntry], since: dt.date, through: dt.date
) -> list[ConditionEntry]:
    """since から through（両端を含む）の、記録のない日に入れる記録。

    前の日（引き継いだ日も含む）の記録を ConditionEntry.carried_to で引き継ぐ。
    記録が1件もなければ、through の日を「普通」（体温・睡眠時間・メモは空）にする。
    最初の記録より前の日と、since より前の日は埋めない（since より前の記録も引き継ぐ元にする）。
    """
    if through < since:
        return []
    by_date = {record.date: record for record in records if record.date <= through}
    if not by_date:
        return [
            ConditionEntry(
                date=through,
                condition=ConditionLevel.NORMAL,
                body_temp_c=None,
                sleep_hours=None,
                memo=None,
            )
        ]
    carried: list[ConditionEntry] = []
    day = min(by_date)
    previous = by_date[day]
    while day < through:
        day += _ONE_DAY
        current = by_date.get(day)
        if current is None:
            current = previous.carried_to(day)
            if day >= since:
                carried.append(current)
        previous = current
    return carried


def fill_blank_details(
    records: Sequence[ConditionEntry], since: dt.date, through: dt.date
) -> list[ConditionEntry]:
    """since から through（両端を含む）の記録のうち、空欄を埋めると変わるものを、埋めた形で返す。

    空の体温・睡眠時間・メモは、項目ごとに、それより前で値のある一番近い日の値で埋める
    （since より前の記録も元にする。体調が「悪い」の日の値も使う）。
    """
    latest = ConditionDetails()
    filled: list[ConditionEntry] = []
    for record in sorted(records, key=lambda r: r.date):
        if record.date > through:
            break
        if record.date >= since:
            updated = record.with_blanks_filled(latest)
            if updated != record:
                filled.append(updated)
        latest = latest.updated_by(record)
    return filled


def seconds_until_next_day(now: dt.datetime, zone: ZoneInfo) -> float:
    """now から、zone での次の0時までの秒数。"""
    local = now.astimezone(zone)
    next_day = dt.datetime.combine(local.date() + _ONE_DAY, dt.time(), tzinfo=zone)
    return max(0.0, (next_day - now).total_seconds())


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class ConditionCarryForwarder:
    def __init__(
        self,
        store: ConditionStore,
        *,
        zone: ZoneInfo,
        since: dt.date,
        retry_interval_s: float,
        clock: Callable[[], dt.datetime] = _utc_now,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self._store = store
        self._zone = zone
        self._since = since
        self._retry_interval_s = retry_interval_s
        self._clock = clock
        self._sleep = sleep

    async def run_forever(self) -> None:
        """すぐに1回埋め、その後は日付が変わるたびに埋める（記録のない日〔今日を含む〕のあとに空欄）。

        DB に書けなければやり直す（どちらも埋めた分は残るので、やり直しても同じ日を二度埋めない）。
        """
        while True:
            try:
                await self.carry_once()
                await self.fill_once()
            except SQLAlchemyError as exc:
                logger.warning("Failed to carry forward conditions (will retry): %s", exc)
                await self._sleep(self._retry_interval_s)
                continue
            # 早めに目覚めても、次の回は同じ日の残りの秒数だけ待ち直すので、日付の変わり目は逃さない
            await self._sleep(seconds_until_next_day(self._clock(), self._zone))

    async def carry_once(self) -> int:
        """始める日から今日までの記録のない日を「普通」で埋める。埋めた日数を返す。"""
        today = self._clock().astimezone(self._zone).date()
        records = await self._store.list_until(today)
        added = await self._store.add_missing(
            carry_forward([record.entry for record in records], self._since, today)
        )
        if added:
            logger.info("Carried forward %d condition record(s) through %s", added, today)
        return added

    async def fill_once(self) -> int:
        """始める日から今日までの記録の空の体温・睡眠時間・メモを埋める。埋めた記録の件数を返す。"""
        today = self._clock().astimezone(self._zone).date()
        records = await self._store.list_until(today)
        filled = await self._store.fill_blanks(
            fill_blank_details([record.entry for record in records], self._since, today)
        )
        if filled:
            logger.info("Filled blank details of %d condition record(s) through %s", filled, today)
        return filled
