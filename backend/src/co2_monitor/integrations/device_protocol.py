"""端末の記録と、端末の API の応答（JSON）の形式（DSN-0040 / DSN-0013）。

記録は端末の API のアクション read_records で読み出す。応答の形式は
firmware/components/record_log/record_log.h の説明と一致させる。
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import IntEnum
from typing import Any, Final

# record_log.cpp の FORMAT_VERSION と同じ値
FORMAT_VERSION: Final = 2


class DeviceResponseError(RuntimeError):
    """端末の応答が読めない（形式が違う・版が合わない）。"""


class RecordType(IntEnum):
    """端末の記録の種類。"""

    READING = 1  # 測定値
    BOOT = 2  # 起動の印（値なし）
    SYNC = 3  # SNTP で時刻が合った（epoch：そのときの UNIX 時刻）


@dataclass(frozen=True, slots=True)
class LogStatus:
    """端末の記録領域の状態（応答のたびに付いてくる）。"""

    log_uid: int
    boot: int
    uptime_s: int
    oldest_id: int
    next_id: int


@dataclass(frozen=True, slots=True)
class LogRecord:
    """端末の記録1件。測定値以外の種類では値は None。SYNC だけが epoch を持つ。"""

    id: int
    boot: int
    type: RecordType
    uptime_s: int
    co2_ppm: int | None = None
    temperature_c: float | None = None
    humidity_pct: float | None = None
    epoch: int | None = None


@dataclass(frozen=True, slots=True)
class RecordBatch:
    """read_records の応答1回分。続きは resume_id から頼む。"""

    status: LogStatus
    records: list[LogRecord]
    resume_id: int


def parse_records_response(data: bytes) -> RecordBatch:
    """read_records の応答（JSON）を読む。読めなければ DeviceResponseError。"""
    try:
        body = json.loads(data)
        version = body["version"]
    except (ValueError, KeyError, TypeError) as exc:
        raise DeviceResponseError(f"malformed response from the device: {exc!r}") from exc
    if version != FORMAT_VERSION:
        raise DeviceResponseError(
            f"unsupported response version {version} (expected {FORMAT_VERSION}); "
            "update the firmware or the backend"
        )
    try:
        return RecordBatch(
            status=LogStatus(
                log_uid=int(body["log_uid"]),
                boot=int(body["boot"]),
                uptime_s=int(body["uptime_s"]),
                oldest_id=int(body["oldest_id"]),
                next_id=int(body["next_id"]),
            ),
            records=[_parse_record(item) for item in body["records"]],
            resume_id=int(body["resume_id"]),
        )
    except (ValueError, KeyError, TypeError) as exc:
        raise DeviceResponseError(f"malformed response from the device: {exc!r}") from exc


def _parse_record(item: Any) -> LogRecord:
    """[id, boot, 種類, uptime_s, a, b, c] を1件の記録にする。"""
    record_id, boot, kind_value, uptime_s, a, b, c = item
    kind = RecordType(kind_value)
    common = (int(record_id), int(boot), kind, int(uptime_s))
    match kind:
        case RecordType.READING:
            return LogRecord(
                *common,
                co2_ppm=None if a is None else int(a),
                temperature_c=_optional_tenths(b),
                humidity_pct=_optional_tenths(c),
            )
        case RecordType.SYNC:
            return LogRecord(*common, epoch=int(a))
        case RecordType.BOOT:
            return LogRecord(*common)


def _optional_tenths(value: Any) -> float | None:
    return None if value is None else int(value) / 10
