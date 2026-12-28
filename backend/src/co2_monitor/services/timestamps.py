"""端末の記録に日時を付ける（DSN-0064 / FR-0019 / FR-0025）。

端末には電池で動く時計がないので、記録は「何回目の起動か」と「起動からの秒数」しか持たない。
起動ごとの開始時刻を次の順で決め、開始時刻＋起動からの秒数を記録の日時にする。

1. いま PC につながっている起動：PC の時刻 − 端末の起動からの秒数（正確）
2. 以前に正確に決めた起動（DB に保存済み）
3. SNTP で時刻が合った起動（SYNC 記録）：合った時刻 − そのときの起動からの秒数（正確）
4. 以前に推定した起動（DB に保存済み）
5. それ以外：次の起動の開始時刻 − この起動の最後の記録の秒数（推定）。
   「この起動が終わった直後に次の起動が始まった」とみなす。電源が切れていた時間だけ遅れる。
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping, Sequence

from co2_monitor.integrations.device_protocol import LogRecord, RecordType
from co2_monitor.models import VALID_RANGES, BootAnchor, IndoorReading, Metric

logger = logging.getLogger(__name__)


def estimate_boot_anchors(
    records: Sequence[LogRecord],
    *,
    current_boot: int,
    current_start: dt.datetime,
    known: Mapping[int, BootAnchor],
) -> dict[int, BootAnchor]:
    """records に出てくる起動ごとの開始時刻を決める。records は id の順に並んでいること。"""
    boots = list(dict.fromkeys(record.boot for record in records))
    anchors: dict[int, BootAnchor] = {}

    for boot in boots:
        if boot == current_boot:
            anchors[boot] = BootAnchor(boot=boot, start=current_start, exact=True)
        elif (saved := known.get(boot)) is not None and saved.exact:
            anchors[boot] = saved
        elif (synced := _start_from_sync(records, boot)) is not None:
            anchors[boot] = BootAnchor(boot=boot, start=synced, exact=True)
        elif saved is not None:
            anchors[boot] = saved

    # 残りは新しい起動から順にさかのぼって推定する
    next_start = current_start
    for boot in reversed(boots):
        if boot not in anchors:
            last_uptime = max(record.uptime_s for record in records if record.boot == boot)
            anchors[boot] = BootAnchor(
                boot=boot,
                start=next_start - dt.timedelta(seconds=last_uptime),
                exact=False,
            )
        next_start = anchors[boot].start
    return anchors


def _start_from_sync(records: Sequence[LogRecord], boot: int) -> dt.datetime | None:
    syncs = [r for r in records if r.boot == boot and r.type is RecordType.SYNC and r.epoch]
    if not syncs:
        return None
    last = syncs[-1]
    assert last.epoch is not None
    return dt.datetime.fromtimestamp(last.epoch, dt.UTC) - dt.timedelta(seconds=last.uptime_s)


def records_to_readings(
    records: Sequence[LogRecord], anchors: Mapping[int, BootAnchor]
) -> list[IndoorReading]:
    """測定値の記録を indoor_readings の行にする。範囲外の値は捨ててログに残す（FR-0025）。"""
    readings: list[IndoorReading] = []
    for record in records:
        if record.type is not RecordType.READING:
            continue
        anchor = anchors[record.boot]
        ts = anchor.start + dt.timedelta(seconds=record.uptime_s)
        co2 = _in_range(Metric.CO2, record.co2_ppm, ts)
        temperature = _in_range(Metric.TEMPERATURE, record.temperature_c, ts)
        humidity = _in_range(Metric.HUMIDITY, record.humidity_pct, ts)
        if co2 is None and temperature is None and humidity is None:
            continue
        readings.append(
            IndoorReading(
                ts=ts,
                co2_ppm=int(co2) if co2 is not None else None,
                temperature_c=temperature,
                humidity_pct=humidity,
                ts_estimated=not anchor.exact,
            )
        )
    return readings


def _in_range(metric: Metric, value: float | None, ts: dt.datetime) -> float | None:
    if value is None:
        return None
    if not VALID_RANGES[metric].contains(value):
        logger.warning(
            "Discarded out-of-range value: %s=%s at %s", metric.value, value, ts.isoformat()
        )
        return None
    return value
