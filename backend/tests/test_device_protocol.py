"""端末の API の応答（JSON。DSN-0013）の読み取りのテスト。"""

from __future__ import annotations

import json
from typing import Any

import pytest

from co2_monitor.integrations.device_protocol import (
    FORMAT_VERSION,
    DeviceResponseError,
    LogRecord,
    LogStatus,
    RecordType,
    parse_records_response,
)


def response(**overrides: Any) -> bytes:
    """record_log.cpp の fill_response() と同じ形の応答。"""
    body: dict[str, Any] = {
        "version": FORMAT_VERSION,
        "log_uid": 3735928559,
        "boot": 7,
        "uptime_s": 600,
        "oldest_id": 1,
        "next_id": 515,
        "resume_id": 260,
        "records": [
            [257, 7, 2, 0, None, None, None],
            [258, 7, 3, 42, 1793750400, None, None],
            [259, 7, 1, 60, 812, 223, 451],
            [260, 7, 1, 120, None, -15, None],
        ],
    }
    body.update(overrides)
    return json.dumps(body).encode()


def test_parse_status_and_records() -> None:
    batch = parse_records_response(response())

    assert batch.status == LogStatus(
        log_uid=3735928559, boot=7, uptime_s=600, oldest_id=1, next_id=515
    )
    assert batch.resume_id == 260
    assert batch.records == [
        LogRecord(id=257, boot=7, type=RecordType.BOOT, uptime_s=0),
        LogRecord(id=258, boot=7, type=RecordType.SYNC, uptime_s=42, epoch=1793750400),
        LogRecord(
            id=259,
            boot=7,
            type=RecordType.READING,
            uptime_s=60,
            co2_ppm=812,
            temperature_c=22.3,
            humidity_pct=45.1,
        ),
        LogRecord(id=260, boot=7, type=RecordType.READING, uptime_s=120, temperature_c=-1.5),
    ]


def test_status_only_response_has_no_records() -> None:
    batch = parse_records_response(response(records=[], resume_id=1))

    assert batch.records == []


def test_other_version_is_rejected() -> None:
    with pytest.raises(DeviceResponseError, match="version 1"):
        parse_records_response(response(version=1))


@pytest.mark.parametrize(
    "data",
    [
        b"not json",
        b"[]",
        response(records=[[1, 7, 9, 0, None, None, None]]),  # 知らない種類
        response(records=[[1, 7, 1, 0, 600]]),  # 欄が足りない
        response(next_id=None),
    ],
)
def test_malformed_response_is_rejected(data: bytes) -> None:
    with pytest.raises(DeviceResponseError, match="malformed"):
        parse_records_response(data)
