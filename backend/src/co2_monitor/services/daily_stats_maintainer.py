"""起動時に、日ごとの集計表（indoor_daily_stats）が今の前提で作られているか確かめる（DSN-0031）。

前提（快適な範囲・タイムゾーン）が変わっていれば（まだ作っていなければ）、全部を作り直す。
DB に書けなければ（ほかの書き込みが長く続いたときなど）、間隔をあけて成功するまでやり直す。
"""

from __future__ import annotations

import asyncio
import logging
from typing import Protocol

from sqlalchemy.exc import SQLAlchemyError

logger = logging.getLogger(__name__)


class DailyStatsStore(Protocol):
    """日ごとの集計表（repositories.DailyStatsRepository）。"""

    async def rebuild_if_stale(self) -> bool: ...


class DailyStatsMaintainer:
    def __init__(self, store: DailyStatsStore, *, retry_interval_s: float) -> None:
        self._store = store
        self._retry_interval_s = retry_interval_s

    async def run_until_current(self) -> None:
        """集計表が今の前提で作られた状態になるまで続ける。"""
        while True:
            try:
                rebuilt = await self._store.rebuild_if_stale()
            except SQLAlchemyError as exc:
                logger.warning("Failed to check daily stats (will retry): %s", exc)
                await asyncio.sleep(self._retry_interval_s)
                continue
            if rebuilt:
                logger.info("Rebuilt daily stats for the current comfort ranges and time zone")
            else:
                logger.info("Daily stats are up to date")
            return
