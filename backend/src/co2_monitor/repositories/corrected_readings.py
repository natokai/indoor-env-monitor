"""室内の値を、補正（FR-0063）を足して読むための式。

indoor_readings には測ったままの値を残し、読むたびに補正を足す。
"""

from __future__ import annotations

from typing import Any, Final

from sqlalchemy import REAL, ColumnElement, Integer, cast, func, select
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.models import VALID_RANGES, IndoorCorrection, Metric
from co2_monitor.schema import indoor_correction, indoor_readings

# 四捨五入のとき、負の値にならないように足しておく値（0.1 単位。補正した温度の下限より十分に大きい）
_TENTHS_OFFSET: Final = 1_000


async def load_correction(conn: AsyncConnection) -> IndoorCorrection:
    """保存してある補正。まだ設定していなければ、補正しない。"""
    row = (await conn.execute(select(indoor_correction))).one_or_none()
    if row is None:
        return IndoorCorrection()
    return IndoorCorrection(
        co2_ppm=row.co2_ppm, temperature_c=row.temperature_c, humidity_pct=row.humidity_pct
    )


def corrected_value(metric: Metric, correction: IndoorCorrection) -> ColumnElement[float]:
    """補正した値。正しい範囲（FR-0025）に収め、値のない記録は空のままにする。"""
    measured: ColumnElement[float] = indoor_readings.c[metric.value]
    amount = correction.amount(metric)
    if amount == 0:
        return measured
    total = measured + amount
    if metric is not Metric.CO2:
        total = _round_to_tenth(total)
    valid = VALID_RANGES[metric]
    return func.min(func.max(total, valid.minimum), valid.maximum)


def _round_to_tenth(value: ColumnElement[float]) -> ColumnElement[Any]:
    """小数1桁にして、足し算の誤差を落とす（ちょうど基準の値を、基準の外と数えないように）。

    SQLite の round() は1行ごとの手間が大きく、日ごとの集計の作り直しが何倍も遅くなるので使わない。
    """
    tenths = cast(value * 10 + _TENTHS_OFFSET + 0.5, Integer) - _TENTHS_OFFSET
    return cast(tenths, REAL) / 10
