"""端末からの記録の取り込み（DSN-0059 / FR-0019 / FR-0023 / FR-0026）のテスト。

実機の代わりに、firmware/components/record_log の fill_response() と同じ応答を返す偽の端末を使う。
"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import AsyncIterator, Collection, Sequence
from contextlib import asynccontextmanager
from typing import Any

import pytest

from co2_monitor.integrations.device_protocol import (
    FORMAT_VERSION,
    RecordBatch,
    parse_records_response,
)
from co2_monitor.integrations.esphome_device import DeviceConnectionError, DeviceNotPairedError
from co2_monitor.models import BootAnchor, DeviceImportLog, ImportOutcome, IndoorReading
from co2_monitor.services.device_sync import DeviceSync

NOW = dt.datetime(2026, 11, 3, 12, 0, tzinfo=dt.UTC)
SLOTS_PER_SECTOR = 256
MAX_RECORDS_PER_RESPONSE = 64  # record_log.cpp と同じ上限

READING, BOOT, SYNC = 1, 2, 3


class FakeDevice:
    """firmware/components/record_log と同じ応答を返す偽の端末。"""

    def __init__(self, *, log_uid: int = 1234, boot: int = 7, uptime_s: int = 100) -> None:
        self.log_uid = log_uid
        self.boot = boot
        self.uptime_s = uptime_s
        self.records: dict[int, list[Any]] = {}
        self.oldest_id = 1
        self.next_id = 1
        self.reachable = True
        self.fail_on_read: int | None = None  # この回数目の読み出しで接続が切れる
        self.reads: list[tuple[int, int]] = []

    # --- 記録 ---
    def add(
        self, boot: int, kind: int, uptime_s: int, a: Any = None, b: Any = None, c: Any = None
    ) -> int:
        record_id = self.next_id
        self.records[record_id] = [boot, kind, uptime_s, a, b, c]
        self.next_id += 1
        if self.next_id % SLOTS_PER_SECTOR == 0:  # 0番の枠は区画の見出し
            self.next_id += 1
        return record_id

    def add_reading(self, boot: int, uptime_s: int, co2: int = 600) -> int:
        return self.add(boot, READING, uptime_s, co2, 225, 451)

    # --- API のアクション read_records（record_log.cpp の fill_response と同じ動き） ---
    def read_records(self, from_id: int, max_count: int) -> bytes:
        self.reads.append((from_id, max_count))
        if self.fail_on_read == len(self.reads):
            raise DeviceConnectionError("connection lost")
        record_id = max(from_id, self.oldest_id)
        left = min(max_count, MAX_RECORDS_PER_RESPONSE)
        items: list[list[Any]] = []
        while left > 0 and record_id < self.next_id:
            if record_id % SLOTS_PER_SECTOR != 0 and record_id in self.records:
                items.append([record_id, *self.records[record_id]])
                left -= 1
            record_id += 1
        return json.dumps(
            {
                "version": FORMAT_VERSION,
                "log_uid": self.log_uid,
                "boot": self.boot,
                "uptime_s": self.uptime_s,
                "oldest_id": self.oldest_id,
                "next_id": self.next_id,
                "resume_id": record_id,
                "records": items,
            }
        ).encode()


class FakeSession:
    def __init__(self, device: FakeDevice, connector: FakeConnector) -> None:
        self._device = device
        self._connector = connector

    async def read_records(self, from_id: int, max_count: int) -> RecordBatch:
        assert self._connector.active == 1
        return parse_records_response(self._device.read_records(from_id, max_count))


class FakeConnector:
    """integrations.esphome_device.open_session の代わり。"""

    def __init__(self, device: FakeDevice) -> None:
        self._device = device
        self.active = 0

    @asynccontextmanager
    async def __call__(self) -> AsyncIterator[FakeSession]:
        if not self._device.reachable:
            raise DeviceConnectionError("could not connect to co2-monitor.local:6053")
        self.active += 1
        try:
            yield FakeSession(self._device, self)
        finally:
            self.active -= 1


class MemoryStore:
    """DeviceImportRepository の代わり（SQL と同じく、正確な開始時刻は推定で上書きしない）。"""

    def __init__(self) -> None:
        self.cursors: dict[int, int] = {}
        self.anchors: dict[tuple[int, int], BootAnchor] = {}
        self.readings: dict[dt.datetime, IndoorReading] = {}
        self.logs: list[DeviceImportLog] = []
        self.fail_saves = False

    async def get_cursor(self, log_uid: int) -> int | None:
        return self.cursors.get(log_uid)

    async def get_anchors(self, log_uid: int, boots: Collection[int]) -> dict[int, BootAnchor]:
        return {b: a for (uid, b), a in self.anchors.items() if uid == log_uid and b in boots}

    async def list_logs(self, limit: int, before: dt.datetime | None) -> list[DeviceImportLog]:
        logs = [log for log in self.logs if before is None or log.ts < before]
        return sorted(logs, key=lambda log: log.ts, reverse=True)[:limit]

    async def add_log(self, log: DeviceImportLog) -> None:
        self.logs.append(log)

    async def save(
        self,
        log_uid: int,
        readings: Sequence[IndoorReading],
        anchors: Collection[BootAnchor],
        next_id: int,
        log: DeviceImportLog,
    ) -> None:
        if self.fail_saves:
            raise RuntimeError("database is down")
        for reading in readings:
            self.readings.setdefault(reading.ts, reading)
        for anchor in anchors:
            saved = self.anchors.get((log_uid, anchor.boot))
            if saved is None or anchor.exact or not saved.exact:
                self.anchors[(log_uid, anchor.boot)] = anchor
        self.cursors[log_uid] = next_id
        self.logs.append(log)


@pytest.fixture
def device() -> FakeDevice:
    # 起動 6：時刻が合わないまま動いた（ルーターが止まっていたなど）。起動 7：いま動いている
    device = FakeDevice(boot=7, uptime_s=100)
    device.add(6, BOOT, 0)
    device.add_reading(6, 60)
    device.add_reading(6, 120)
    device.add_reading(6, 180)
    device.add(7, BOOT, 0)
    device.add_reading(7, 60)
    return device


@pytest.fixture
def store() -> MemoryStore:
    return MemoryStore()


@pytest.fixture
def connector(device: FakeDevice) -> FakeConnector:
    return FakeConnector(device)


def make_sync(store: MemoryStore, connector: FakeConnector, read_batch: int = 3) -> DeviceSync:
    # read_batch を小さくして、何回かに分けて読み出させる
    return DeviceSync(store=store, connect=connector, read_batch=read_batch, clock=lambda: NOW)


def stored(store: MemoryStore) -> list[tuple[dt.datetime, int | None, bool]]:
    return [(r.ts, r.co2_ppm, r.ts_estimated) for _, r in sorted(store.readings.items())]


async def test_imports_all_records_with_exact_and_estimated_times(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    await make_sync(store, connector).import_records()

    start7 = NOW - dt.timedelta(seconds=100)
    start6 = start7 - dt.timedelta(
        seconds=180
    )  # 起動 6 の最後の記録の直後に起動 7 が始まったとみなす
    assert stored(store) == [
        (start6 + dt.timedelta(seconds=60), 600, True),
        (start6 + dt.timedelta(seconds=120), 600, True),
        (start6 + dt.timedelta(seconds=180), 600, True),
        (start7 + dt.timedelta(seconds=60), 600, False),
    ]
    assert store.anchors[(device.log_uid, 7)] == BootAnchor(boot=7, start=start7, exact=True)
    assert store.anchors[(device.log_uid, 6)].exact is False
    assert store.cursors[device.log_uid] == device.next_id
    # 最初は状態だけを聞き、そのあと3件ずつ読む
    assert device.reads == [(0, 0), (1, 3), (4, 3)]
    assert connector.active == 0  # 終わったら閉じる


async def test_sntp_sync_makes_an_earlier_boot_exact(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    synced_at = NOW - dt.timedelta(hours=1)
    device.records.clear()
    device.add(6, BOOT, 0)
    device.add(6, SYNC, 30, int(synced_at.timestamp()))
    device.add_reading(6, 90)

    await make_sync(store, connector).import_records()

    assert stored(store) == [(synced_at + dt.timedelta(seconds=60), 600, False)]


async def test_second_import_reads_only_new_records(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    sync = make_sync(store, connector)
    await sync.import_records()
    device.add_reading(7, 120, co2=1200)
    device.reads.clear()

    await sync.import_records()

    assert store.logs[-1].readings == 1
    assert stored(store)[-1] == (NOW + dt.timedelta(seconds=20), 1200, False)
    assert device.reads == [(0, 0), (device.next_id - 1, 3)]


async def test_import_without_new_records_is_still_logged(
    store: MemoryStore, connector: FakeConnector
) -> None:
    sync = make_sync(store, connector)
    await sync.import_records()

    await sync.import_records()

    assert [log.readings for log in store.logs][1:] == [0]


async def test_records_that_failed_to_write_are_skipped(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    lost_id = device.add_reading(7, 120)
    device.add_reading(7, 180)
    del device.records[lost_id]  # 書き込みに失敗した枠（CRC が合わない）

    await make_sync(store, connector).import_records()

    assert len(store.readings) == 5
    assert store.cursors[device.log_uid] == device.next_id


async def test_overwritten_records_are_reported(
    device: FakeDevice,
    store: MemoryStore,
    connector: FakeConnector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    store.cursors[device.log_uid] = 1
    device.oldest_id = 3  # 1・2 番は取り込む前に上書きされた

    await make_sync(store, connector).import_records()

    assert [(log.readings, log.records_lost) for log in store.logs] == [(3, True)]
    assert "overwritten" in caplog.text
    assert len(store.readings) == 3  # 起動 6 の 120・180 秒と、起動 7 の 60 秒


async def test_failed_save_keeps_the_import_position(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    sync = make_sync(store, connector)
    store.fail_saves = True

    with pytest.raises(RuntimeError, match="database is down"):
        await sync.import_records()

    assert store.cursors == {}
    store.fail_saves = False
    await sync.import_records()
    assert len(store.readings) == 4


@pytest.mark.parametrize("fail_on_read", [1, 3])
async def test_unreachable_device_saves_nothing(
    device: FakeDevice,
    store: MemoryStore,
    connector: FakeConnector,
    caplog: pytest.LogCaptureFixture,
    fail_on_read: int,
) -> None:
    device.fail_on_read = fail_on_read  # 1：最初の問い合わせ、3：読み出しの途中で切れる

    await make_sync(store, connector).import_records()

    assert "connection lost" in caplog.text
    assert store.logs == [DeviceImportLog.failed(NOW)]
    assert store.readings == {}
    assert store.cursors == {}
    assert connector.active == 0


async def test_a_device_not_set_up_yet_is_not_a_failure(store: MemoryStore) -> None:
    @asynccontextmanager
    async def not_paired() -> AsyncIterator[FakeSession]:
        raise DeviceNotPairedError
        yield

    await DeviceSync(store=store, connect=not_paired, read_batch=64).import_records()

    assert store.logs == []


async def test_device_not_found(
    device: FakeDevice,
    store: MemoryStore,
    connector: FakeConnector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    device.reachable = False

    await make_sync(store, connector).import_records()

    assert "could not connect" in caplog.text
    assert store.logs == [DeviceImportLog.failed(NOW)]


async def test_log_changed_during_import_is_an_error(
    device: FakeDevice,
    store: MemoryStore,
    connector: FakeConnector,
    caplog: pytest.LogCaptureFixture,
) -> None:
    original = device.read_records

    def reformat_after_first_read(from_id: int, max_count: int) -> bytes:
        data = original(from_id, max_count)
        device.log_uid = 9999  # 記録領域が初期化された
        return data

    device.read_records = reformat_after_first_read  # type: ignore[method-assign]

    await make_sync(store, connector).import_records()

    assert "changed during import" in caplog.text
    assert store.readings == {}
    assert store.logs == [DeviceImportLog.failed(NOW)]


async def test_each_import_is_logged(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    sync = make_sync(store, connector)
    await sync.import_records()
    device.reachable = False
    await sync.import_records()

    assert store.logs == [
        DeviceImportLog(
            ts=NOW, result=ImportOutcome.OK, readings=4, estimated=3, records_lost=False
        ),
        DeviceImportLog.failed(NOW),
    ]
    assert await sync.list_imports(1, None) == [store.logs[0]]
    assert await sync.list_imports(1, NOW) == []


async def test_failed_save_is_not_logged(
    device: FakeDevice, store: MemoryStore, connector: FakeConnector
) -> None:
    store.fail_saves = True

    with pytest.raises(RuntimeError):
        await make_sync(store, connector).import_records()

    assert store.logs == []
