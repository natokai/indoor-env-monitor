"""記録の日時の決め方（DSN-0064 / FR-0025）のテスト。"""

from __future__ import annotations

import datetime as dt

import pytest

from co2_monitor.integrations.device_protocol import LogRecord, RecordType
from co2_monitor.models import BootAnchor, IndoorReading
from co2_monitor.services.timestamps import estimate_boot_anchors, records_to_readings

NOW = dt.datetime(2026, 11, 3, 12, 0, tzinfo=dt.UTC)


class Log:
    """id を順に振りながら記録を作る。"""

    def __init__(self) -> None:
        self.records: list[LogRecord] = []

    def boot(self, boot: int) -> None:
        self._add(boot, RecordType.BOOT, 0)

    def sync(self, boot: int, uptime_s: int, at: dt.datetime) -> None:
        self._add(boot, RecordType.SYNC, uptime_s, epoch=int(at.timestamp()))

    def reading(self, boot: int, uptime_s: int, co2: int | None = 600) -> None:
        self._add(boot, RecordType.READING, uptime_s, co2_ppm=co2, temperature_c=22.0)

    def _add(
        self,
        boot: int,
        kind: RecordType,
        uptime_s: int,
        *,
        co2_ppm: int | None = None,
        temperature_c: float | None = None,
        epoch: int | None = None,
    ) -> None:
        self.records.append(
            LogRecord(
                id=len(self.records) + 1,
                boot=boot,
                type=kind,
                uptime_s=uptime_s,
                co2_ppm=co2_ppm,
                temperature_c=temperature_c,
                epoch=epoch,
            )
        )


def times(readings: list[IndoorReading]) -> list[tuple[dt.datetime, bool]]:
    return [(r.ts, r.ts_estimated) for r in readings]


def test_current_boot_uses_pc_time_at_import() -> None:
    log = Log()
    log.boot(7)
    log.reading(7, 60)
    start = NOW - dt.timedelta(seconds=100)

    anchors = estimate_boot_anchors(log.records, current_boot=7, current_start=start, known={})

    assert times(records_to_readings(log.records, anchors)) == [
        (start + dt.timedelta(seconds=60), False)
    ]


def test_previous_boots_are_chained_back_from_the_current_boot() -> None:
    # 時刻が合わないまま2回起動（停電でルーターも止まっていたなど）→ 起動 7 のときに取り込む
    log = Log()
    log.boot(5)
    log.reading(5, 60)
    log.reading(5, 300)
    log.boot(6)
    log.reading(6, 60)
    log.reading(6, 120)
    log.boot(7)
    start7 = NOW - dt.timedelta(seconds=100)

    anchors = estimate_boot_anchors(log.records, current_boot=7, current_start=start7, known={})

    start6 = start7 - dt.timedelta(seconds=120)  # 起動 6 の最後の記録の直後に起動 7 が始まった
    start5 = start6 - dt.timedelta(seconds=300)
    assert anchors[6] == BootAnchor(boot=6, start=start6, exact=False)
    assert anchors[5] == BootAnchor(boot=5, start=start5, exact=False)
    assert times(records_to_readings(log.records, anchors)) == [
        (start5 + dt.timedelta(seconds=60), True),
        (start5 + dt.timedelta(seconds=300), True),
        (start6 + dt.timedelta(seconds=60), True),
        (start6 + dt.timedelta(seconds=120), True),
    ]


def test_sync_record_gives_an_exact_start() -> None:
    # 起動 6 は途中で SNTP の時刻が合った
    synced_at = NOW - dt.timedelta(hours=5)
    log = Log()
    log.boot(6)
    log.sync(6, 30, synced_at)
    log.reading(6, 3600)
    log.boot(7)

    anchors = estimate_boot_anchors(log.records, current_boot=7, current_start=NOW, known={})

    assert anchors[6] == BootAnchor(boot=6, start=synced_at - dt.timedelta(seconds=30), exact=True)
    assert records_to_readings(log.records, anchors)[0].ts_estimated is False


def test_saved_anchor_is_preferred_and_exact_beats_estimated() -> None:
    log = Log()
    log.reading(4, 100)  # 起動 4 の残り（以前に正確な開始時刻を保存済み）
    log.boot(5)
    log.reading(5, 100)  # 起動 5（以前に推定した開始時刻を保存済み）
    log.boot(6)
    saved4 = BootAnchor(boot=4, start=NOW - dt.timedelta(days=2), exact=True)
    saved5 = BootAnchor(boot=5, start=NOW - dt.timedelta(days=1), exact=False)

    anchors = estimate_boot_anchors(
        log.records, current_boot=6, current_start=NOW, known={4: saved4, 5: saved5}
    )

    assert anchors[4] == saved4
    assert anchors[5] == saved5


def test_current_boot_is_reanchored_even_if_saved() -> None:
    log = Log()
    log.reading(7, 100)
    saved = BootAnchor(boot=7, start=NOW - dt.timedelta(hours=1), exact=True)

    anchors = estimate_boot_anchors(
        log.records, current_boot=7, current_start=NOW, known={7: saved}
    )

    assert anchors[7].start == NOW


@pytest.mark.parametrize(
    ("co2", "temperature", "humidity", "expected"),
    [
        (40_001, 22.0, 50.0, (None, 22.0, 50.0)),
        (800, 60.1, 50.0, (800, None, 50.0)),
        (800, 22.0, -0.1, (800, 22.0, None)),
    ],
)
def test_out_of_range_values_are_dropped(
    co2: int, temperature: float, humidity: float, expected: tuple[object, ...]
) -> None:
    record = LogRecord(
        id=1,
        boot=1,
        type=RecordType.READING,
        uptime_s=60,
        co2_ppm=co2,
        temperature_c=temperature,
        humidity_pct=humidity,
    )
    anchors = {1: BootAnchor(boot=1, start=NOW, exact=True)}

    [reading] = records_to_readings([record], anchors)

    assert (reading.co2_ppm, reading.temperature_c, reading.humidity_pct) == expected


def test_rows_without_any_valid_value_and_non_readings_are_skipped() -> None:
    log = Log()
    log.boot(1)
    log.reading(1, 60, co2=None)  # 温度だけある
    log.records.append(
        LogRecord(id=99, boot=1, type=RecordType.READING, uptime_s=120, co2_ppm=99_999)
    )
    anchors = {1: BootAnchor(boot=1, start=NOW, exact=True)}

    readings = records_to_readings(log.records, anchors)

    assert [(r.co2_ppm, r.temperature_c) for r in readings] == [(None, 22.0)]
