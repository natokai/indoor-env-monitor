"""端末からの自動の取り込み（FR-0019）と、間隔の変更（FR-0067）のテスト。時計と待つ処理を差し替える。"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator

import pytest
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.services.device_import_scheduler import DeviceImportScheduler

MINUTE_S = 60.0


class FakeTime:
    """待つ処理は、テストが進めるまで止まる。"""

    def __init__(self) -> None:
        self.now = 1000.0
        self.waits: list[float] = []
        self._changed = asyncio.Condition()

    def clock(self) -> float:
        return self.now

    async def wait(self, event: asyncio.Event, timeout_s: float) -> None:
        deadline = self.now + timeout_s
        self.waits.append(timeout_s)
        woken = asyncio.create_task(event.wait())
        try:
            while self.now < deadline and not event.is_set():
                timer = asyncio.create_task(self._next_advance())
                await asyncio.wait({woken, timer}, return_when=asyncio.FIRST_COMPLETED)
                timer.cancel()
        finally:
            woken.cancel()

    async def _next_advance(self) -> None:
        async with self._changed:
            await self._changed.wait()

    async def advance(self, seconds: float) -> None:
        self.now += seconds
        async with self._changed:
            self._changed.notify_all()
        await settle()


async def settle() -> None:
    """動ける処理を、待ちに入るまで進める。"""
    for _ in range(20):
        await asyncio.sleep(0)


class FakeDevice:
    def __init__(self, time: FakeTime) -> None:
        self._time = time
        self.started_at: list[float] = []
        self.duration_s = 0.0
        self.error: Exception | None = None

    async def import_records(self) -> None:
        self.started_at.append(self._time.now - 1000.0)
        self._time.now += self.duration_s
        await asyncio.sleep(0)
        if self.error is not None:
            raise self.error


class FakeStore:
    def __init__(self, interval_min: int) -> None:
        self.interval_min = interval_min
        self.fail = False

    async def get(self) -> int:
        return self.interval_min

    async def save(self, interval_min: int) -> None:
        if self.fail:
            raise SQLAlchemyError("database is locked")
        self.interval_min = interval_min


@pytest.fixture
def time() -> FakeTime:
    return FakeTime()


@pytest.fixture
def device(time: FakeTime) -> FakeDevice:
    return FakeDevice(time)


@pytest.fixture
def store() -> FakeStore:
    return FakeStore(10)


@pytest.fixture
async def scheduler(
    time: FakeTime, device: FakeDevice, store: FakeStore
) -> AsyncIterator[DeviceImportScheduler]:
    scheduler = DeviceImportScheduler(device, store, clock=time.clock, wait=time.wait)
    yield scheduler
    await scheduler.stop()


async def test_imports_at_once_and_then_at_the_saved_interval(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime
) -> None:
    await scheduler.start()
    await settle()
    assert scheduler.interval_min == 10
    assert device.started_at == [0]

    await time.advance(10 * MINUTE_S - 1)
    assert device.started_at == [0]
    await time.advance(1)
    assert device.started_at == [0, 600]


async def test_the_interval_is_counted_from_the_start_of_the_import(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime
) -> None:
    device.duration_s = 15
    await scheduler.start()
    await settle()

    assert time.waits == [585]


async def test_an_import_longer_than_the_interval_does_not_overlap(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime, store: FakeStore
) -> None:
    store.interval_min = 1
    device.duration_s = 90
    await scheduler.start()
    await settle()

    assert device.started_at[:3] == [0, 90, 180]


async def test_a_shorter_interval_takes_effect_at_once(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime, store: FakeStore
) -> None:
    await scheduler.start()
    await settle()
    await time.advance(5 * MINUTE_S)

    await scheduler.change(5)
    await settle()

    assert (scheduler.interval_min, store.interval_min) == (5, 5)
    assert device.started_at == [0, 300]


async def test_a_longer_interval_waits_for_the_rest(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime
) -> None:
    await scheduler.start()
    await settle()
    await time.advance(5 * MINUTE_S)

    await scheduler.change(60)
    await time.advance(54 * MINUTE_S)
    assert device.started_at == [0]
    await time.advance(1 * MINUTE_S)
    assert device.started_at == [0, 3600]


async def test_import_now_does_not_wait_for_the_next_time(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime
) -> None:
    await scheduler.start()
    await settle()
    await time.advance(3 * MINUTE_S)

    scheduler.import_now()
    await settle()
    assert device.started_at == [0, 180]

    # 頼んだのは1回だけで、次はそこから数える
    await time.advance(10 * MINUTE_S)
    assert device.started_at == [0, 180, 780]


async def test_the_interval_is_kept_when_it_cannot_be_saved(
    scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime, store: FakeStore
) -> None:
    await scheduler.start()
    await settle()
    store.fail = True

    with pytest.raises(SQLAlchemyError):
        await scheduler.change(1)

    assert scheduler.interval_min == 10
    await time.advance(5 * MINUTE_S)
    assert device.started_at == [0]


@pytest.mark.parametrize("error", [SQLAlchemyError("database is locked"), RuntimeError("bug")])
async def test_a_failed_import_does_not_stop_the_schedule(
    scheduler: DeviceImportScheduler,
    device: FakeDevice,
    time: FakeTime,
    caplog: pytest.LogCaptureFixture,
    error: Exception,
) -> None:
    device.error = error
    with caplog.at_level(logging.ERROR):
        await scheduler.start()
        await settle()
    assert "Failed to import records" in caplog.text

    await time.advance(10 * MINUTE_S)
    assert device.started_at == [0, 600]


async def test_stops(scheduler: DeviceImportScheduler, device: FakeDevice, time: FakeTime) -> None:
    await scheduler.start()
    await settle()

    await scheduler.stop()
    await time.advance(60 * MINUTE_S)

    assert device.started_at == [0]


async def test_the_real_wait_ends_by_the_event_or_the_time() -> None:
    from co2_monitor.services.device_import_scheduler import wait_for_event

    event = asyncio.Event()
    await wait_for_event(event, 0.001)
    assert not event.is_set()

    event.set()
    async with asyncio.timeout(5):
        await wait_for_event(event, 3600)
