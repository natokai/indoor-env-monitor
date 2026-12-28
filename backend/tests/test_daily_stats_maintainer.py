"""起動時の日ごとの集計表の確認（DSN-0031）のテスト。"""

from __future__ import annotations

from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.services.daily_stats_maintainer import DailyStatsMaintainer


class FlakyStore:
    """最初の failures 回は DB に書けない。"""

    def __init__(self, failures: int) -> None:
        self.failures = failures
        self.calls = 0

    async def rebuild_if_stale(self) -> bool:
        self.calls += 1
        if self.calls <= self.failures:
            raise SQLAlchemyError("database is locked")
        return True


async def test_retries_until_the_database_is_reachable() -> None:
    store = FlakyStore(failures=2)

    await DailyStatsMaintainer(store, retry_interval_s=0).run_until_current()

    assert store.calls == 3


async def test_stops_after_the_first_success() -> None:
    store = FlakyStore(failures=0)

    await DailyStatsMaintainer(store, retry_interval_s=0).run_until_current()

    assert store.calls == 1
