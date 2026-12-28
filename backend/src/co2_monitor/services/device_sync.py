"""端末からの記録の取り込み（DSN-0059 / FR-0019 / FR-0026）。

1回の取り込みで、端末へ接続し、まだ取り込んでいない記録をすべて読み出して保存する。
接続は処理が終わったら閉じる。取り込みの結果は履歴に残す（端末につながらなかった回も。FR-0026）。
いつ取り込むかは services.device_import_scheduler が決める。
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable, Collection, Sequence
from contextlib import AbstractAsyncContextManager
from dataclasses import dataclass
from typing import Protocol

from co2_monitor.integrations.device_protocol import LogRecord, LogStatus, RecordBatch
from co2_monitor.integrations.esphome_device import DeviceConnectionError, DeviceNotPairedError
from co2_monitor.models import (
    BootAnchor,
    DeviceImportLog,
    ImportOutcome,
    IndoorReading,
)
from co2_monitor.services.timestamps import estimate_boot_anchors, records_to_readings

logger = logging.getLogger(__name__)


class DeviceSession(Protocol):
    """端末への接続1本（integrations.esphome_device.EsphomeSession）。"""

    async def read_records(self, from_id: int, max_count: int) -> RecordBatch: ...


class ImportStore(Protocol):
    """取り込んだ記録の保存先（repositories.DeviceImportRepository）。"""

    async def get_cursor(self, log_uid: int) -> int | None: ...

    async def get_anchors(self, log_uid: int, boots: Collection[int]) -> dict[int, BootAnchor]: ...

    async def list_logs(self, limit: int, before: dt.datetime | None) -> list[DeviceImportLog]: ...

    async def add_log(self, log: DeviceImportLog) -> None: ...

    async def save(
        self,
        log_uid: int,
        readings: Sequence[IndoorReading],
        anchors: Collection[BootAnchor],
        next_id: int,
        log: DeviceImportLog,
    ) -> None: ...


type Connect = Callable[[], AbstractAsyncContextManager[DeviceSession]]
type Clock = Callable[[], dt.datetime]


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


@dataclass(frozen=True, slots=True)
class _Fetched:
    """端末から読み出した分。"""

    status: LogStatus  # 最後の応答の状態
    current_start: dt.datetime  # いま動いている起動の開始時刻（PC の時刻 − 起動からの秒数）
    records: list[LogRecord]
    next_cursor: int
    records_lost: bool


class DeviceSync:
    def __init__(
        self, *, store: ImportStore, connect: Connect, read_batch: int, clock: Clock = _utc_now
    ) -> None:
        self._store = store
        self._connect = connect
        self._read_batch = read_batch
        self._clock = clock

    async def list_imports(self, limit: int, before: dt.datetime | None) -> list[DeviceImportLog]:
        """取り込みの履歴（新しい順。before があれば、それより前だけ。FR-0026）。"""
        return await self._store.list_logs(limit, before)

    async def import_records(self) -> None:
        """端末にたまった未取り込みの記録をすべて読み出して保存する（FR-0019）。

        端末に届かないか、応答がおかしければ、失敗を履歴に残して終わる。
        端末をまだ準備していなければ、何もしない（失敗ではないので、履歴にも残さない）。
        保存に失敗したら取り込み位置を進めないので、次の取り込みで読み直す。
        """
        try:
            async with self._connect() as session:
                fetched = await self._fetch_new_records(session)
        except DeviceNotPairedError:
            logger.info("The device has not been set up yet; nothing to import")
            return
        except DeviceConnectionError as exc:
            logger.warning("Could not import records from the device: %s", exc)
            await self._store.add_log(DeviceImportLog.failed(self._clock()))
            return
        await self._save(fetched)

    async def _fetch_new_records(self, session: DeviceSession) -> _Fetched:
        # まず状態だけを聞いて、どこから読むかを決める
        status = (await session.read_records(0, 0)).status
        received_at = self._clock()
        saved = await self._store.get_cursor(status.log_uid)

        cursor = status.oldest_id if saved is None else saved
        records_lost = False
        if saved is not None and saved < status.oldest_id:
            logger.warning(
                "Some records were overwritten on the device before import (ids %d-%d)",
                saved,
                status.oldest_id - 1,
            )
            cursor = status.oldest_id
            records_lost = True
        elif saved is not None and saved > status.next_id:
            logger.warning("Import position %d is ahead of the device; starting over", saved)
            cursor = status.oldest_id

        records: list[LogRecord] = []
        while cursor < status.next_id:
            batch = await session.read_records(cursor, self._read_batch)
            received_at = self._clock()
            if batch.status.log_uid != status.log_uid or batch.resume_id <= cursor:
                raise DeviceConnectionError("device record log changed during import")
            records.extend(batch.records)
            cursor = batch.resume_id
            status = batch.status

        return _Fetched(
            status=status,
            current_start=received_at - dt.timedelta(seconds=status.uptime_s),
            records=records,
            next_cursor=cursor,
            records_lost=records_lost,
        )

    async def _save(self, fetched: _Fetched) -> None:
        """日時を決めて保存する（記録がなくても、取り込んだ時刻は残す）。"""
        log_uid = fetched.status.log_uid
        known = await self._store.get_anchors(log_uid, {r.boot for r in fetched.records})
        anchors = estimate_boot_anchors(
            fetched.records,
            current_boot=fetched.status.boot,
            current_start=fetched.current_start,
            known=known,
        )
        readings = records_to_readings(fetched.records, anchors)
        estimated = sum(r.ts_estimated for r in readings)
        log = DeviceImportLog(
            ts=self._clock(),
            result=ImportOutcome.OK,
            readings=len(readings),
            estimated=estimated,
            records_lost=fetched.records_lost,
        )
        await self._store.save(log_uid, readings, list(anchors.values()), fetched.next_cursor, log)

        logger.info(
            "Imported %d readings from the device (%d with estimated time)",
            len(readings),
            estimated,
        )
