"""端末の記録を、起動時と一定間隔で自動で取り込む（FR-0019）。間隔は画面で変えられる（FR-0067）。

画面を開いていなくても動く。1つのタスクが順に取り込むので、取り込みは同時に1つだけになる。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Awaitable, Callable
from typing import Protocol

from co2_monitor.models import DEFAULT_IMPORT_INTERVAL_MIN

logger = logging.getLogger(__name__)


class RecordImporter(Protocol):
    """端末からの取り込み（services.device_sync.DeviceSync）。"""

    async def import_records(self) -> None: ...


class ImportIntervalStore(Protocol):
    """間隔の保存先（repositories.ImportIntervalRepository）。"""

    async def get(self) -> int: ...

    async def save(self, interval_min: int) -> None: ...


async def wait_for_event(event: asyncio.Event, timeout_s: float) -> None:
    """event が起きるか、timeout_s 秒たつまで待つ。"""
    with contextlib.suppress(TimeoutError):
        async with asyncio.timeout(timeout_s):
            await event.wait()


class DeviceImportScheduler:
    def __init__(
        self,
        device: RecordImporter,
        store: ImportIntervalStore,
        *,
        clock: Callable[[], float] = time.monotonic,
        wait: Callable[[asyncio.Event, float], Awaitable[None]] = wait_for_event,
    ) -> None:
        self._device = device
        self._store = store
        self._clock = clock
        self._wait = wait
        self._interval_min = DEFAULT_IMPORT_INTERVAL_MIN
        # 待つのをやめて、いつ取り込むかを決め直す合図
        self._wake = asyncio.Event()
        self._import_requested = False
        # 変更を1つずつ行う（保存した値と、いま使う値をそろえる）
        self._changing = asyncio.Lock()
        self._running: asyncio.Task[None] | None = None

    @property
    def interval_min(self) -> int:
        """いまの間隔[分]。"""
        return self._interval_min

    async def start(self) -> None:
        """保存してある間隔で、自動の取り込みを始める。"""
        self._interval_min = await self._store.get()
        self._running = asyncio.create_task(self._run_forever(), name="device-import")

    async def stop(self) -> None:
        if self._running is not None:
            self._running.cancel()
            await asyncio.gather(self._running, return_exceptions=True)
            self._running = None

    async def change(self, interval_min: int) -> None:
        """間隔を保存し、いま待っている回からすぐに使う。保存できなければ、前の間隔のまま続ける。"""
        async with self._changing:
            await self._store.save(interval_min)
            self._interval_min = interval_min
            self._wake.set()
            logger.info("Device import interval set to %d min", interval_min)

    def import_now(self) -> None:
        """次の回を待たずに取り込む（端末を準備した直後に使う。DSN-0057）。取り込み中なら、そのあと。"""
        self._import_requested = True
        self._wake.set()

    async def _run_forever(self) -> None:
        while True:
            self._import_requested = False
            started = self._clock()
            await self._import_once()
            # 間隔が変わったら、取り込みを始めた時刻から数え直す
            while (
                not self._import_requested
                and (rest_s := started + self._interval_min * 60 - self._clock()) > 0
            ):
                self._wake.clear()
                await self._wait(self._wake, rest_s)

    async def _import_once(self) -> None:
        try:
            await self._device.import_records()
        except Exception:
            # 1回の失敗で自動の取り込みを止めない（止まると、端末の古い記録から失われる）
            logger.exception("Failed to import records from the device (will retry)")
