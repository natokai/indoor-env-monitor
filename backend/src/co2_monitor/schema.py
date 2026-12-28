"""DB の表の定義（DSN-0023）。日時は UTC、日付は表示用のタイムゾーンの日付で持つ。"""

from __future__ import annotations

import datetime as dt
from enum import StrEnum
from typing import Final

from sqlalchemy import (
    JSON,
    REAL,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    Dialect,
    Integer,
    MetaData,
    Table,
    Text,
    TypeDecorator,
    column,
    func,
)

from co2_monitor.models import (
    BODY_TEMP_RANGE_C,
    CORRECTION_RANGES,
    IMPORT_INTERVAL_RANGE_MIN,
    LATITUDE_RANGE,
    LONGITUDE_RANGE,
    MEMO_MAX_LENGTH,
    PRECIP_PROB_RANGE,
    SLEEP_HOURS_RANGE,
    VALID_RANGES,
    ConditionLevel,
    ImportOutcome,
    Metric,
    ValueRange,
    WeatherSource,
)

_EPOCH: Final = dt.datetime(1970, 1, 1, tzinfo=dt.UTC)
_MICROSECOND: Final = dt.timedelta(microseconds=1)


def to_epoch_microseconds(value: dt.datetime) -> int:
    if value.tzinfo is None:
        raise ValueError("a datetime without a time zone cannot be stored")
    return (value - _EPOCH) // _MICROSECOND


class UtcDateTime(TypeDecorator[dt.datetime]):
    """日時を、1970年1月1日（UTC）からのマイクロ秒（整数）で保存する。

    SQLite には日時の型がない。整数の主キーは行の番号を兼ねるので、時刻の範囲を速く読める。
    """

    impl = Integer
    cache_ok = True

    def process_bind_param(self, value: dt.datetime | None, dialect: Dialect) -> int | None:
        return None if value is None else to_epoch_microseconds(value)

    def process_result_value(self, value: int | None, dialect: Dialect) -> dt.datetime | None:
        return None if value is None else _EPOCH + value * _MICROSECOND


def _within(name: str, valid: ValueRange) -> CheckConstraint:
    return CheckConstraint(column(name).between(valid.minimum, valid.maximum))


def _one_of(name: str, choices: type[StrEnum]) -> CheckConstraint:
    return CheckConstraint(column(name).in_([choice.value for choice in choices]))


def _time_key() -> Column[dt.datetime]:
    return Column("ts", UtcDateTime, primary_key=True, autoincrement=False)


metadata: Final = MetaData()

# 室内の値（FR-0019）。端末の記録1件ごとに1行。補正（FR-0064）は足さず、測ったままの値を残す
indoor_readings: Final = Table(
    "indoor_readings",
    metadata,
    _time_key(),
    Column(Metric.CO2.value, Integer),
    Column(Metric.TEMPERATURE.value, REAL),
    Column(Metric.HUMIDITY.value, REAL),
    # true：時刻が分からなかった起動中の記録で、時刻を推定した（FR-0024）
    Column("ts_estimated", Boolean, nullable=False, default=False),
    *(_within(metric.value, valid) for metric, valid in VALID_RANGES.items()),
)

# 測定値の補正（FR-0063）。1行だけ。まだ設定していなければ行はない
indoor_correction: Final = Table(
    "indoor_correction",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column(Metric.CO2.value, Integer, nullable=False),
    Column(Metric.TEMPERATURE.value, REAL, nullable=False),
    Column(Metric.HUMIDITY.value, Integer, nullable=False),
    CheckConstraint(column("id") == 1),
    *(_within(metric.value, valid) for metric, valid in CORRECTION_RANGES.items()),
)

# 基準値の設定（FR-0065）。1行だけ。まだ設定していなければ行はない
comfort_ranges: Final = Table(
    "comfort_ranges",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("co2_max_ppm", Integer, nullable=False),
    Column("temperature_min_c", REAL, nullable=False),
    Column("temperature_max_c", REAL, nullable=False),
    Column("humidity_min_pct", Integer, nullable=False),
    Column("humidity_max_pct", Integer, nullable=False),
    CheckConstraint(column("id") == 1),
    _within("co2_max_ppm", VALID_RANGES[Metric.CO2]),
    _within("temperature_min_c", VALID_RANGES[Metric.TEMPERATURE]),
    _within("temperature_max_c", VALID_RANGES[Metric.TEMPERATURE]),
    _within("humidity_min_pct", VALID_RANGES[Metric.HUMIDITY]),
    _within("humidity_max_pct", VALID_RANGES[Metric.HUMIDITY]),
    CheckConstraint(column("temperature_min_c") < column("temperature_max_c")),
    CheckConstraint(column("humidity_min_pct") < column("humidity_max_pct")),
)

# 端末から自動で取り込む間隔（FR-0067）。1行だけ。まだ設定していなければ行はない
import_interval: Final = Table(
    "import_interval",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("interval_min", Integer, nullable=False),
    CheckConstraint(column("id") == 1),
    _within("interval_min", IMPORT_INTERVAL_RANGE_MIN),
)

# 端末の API の鍵（FR-0009）。1行だけ。画面から端末を準備するときに作る
device_key: Final = Table(
    "device_key",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("api_key", Text, nullable=False),
    # この鍵を端末に設定できた時刻。空なら、まだ設定できていない
    Column("paired_at", UtcDateTime),
    CheckConstraint(column("id") == 1),
)

# 端末の起動ごとの開始時刻（DSN-0064）
device_boots: Final = Table(
    "device_boots",
    metadata,
    Column("log_uid", Integer, primary_key=True),
    Column("boot", Integer, primary_key=True),
    Column("start_ts", UtcDateTime, nullable=False),
    # true：PC の時刻か SNTP の時刻から求めた／false：推定
    Column("exact", Boolean, nullable=False),
)

# 端末の記録をどこまで取り込んだか（DSN-0041）
device_import_state: Final = Table(
    "device_import_state",
    metadata,
    Column("log_uid", Integer, primary_key=True, autoincrement=False),
    Column("next_id", Integer, nullable=False),
    # 新しい記録がなかった回も更新する
    Column("updated_at", UtcDateTime, nullable=False),
)

# 取り込みの履歴（FR-0026）。つながらなかった回も残す
device_imports: Final = Table(
    "device_imports",
    metadata,
    _time_key(),
    Column("result", Text, nullable=False),
    Column("readings", Integer, nullable=False),
    Column("estimated", Integer, nullable=False),
    Column("records_lost", Boolean, nullable=False),
    _one_of("result", ImportOutcome),
    CheckConstraint(column("readings") >= 0),
    CheckConstraint(column("estimated") >= 0),
)

# 外の現在の天気（FR-0027）
weather_current: Final = Table(
    "weather_current",
    metadata,
    _time_key(),
    Column("source", Text, nullable=False),
    Column("temperature_c", REAL),
    Column("humidity_pct", REAL),
    Column("weather_code", Integer),
    Column("fetched_at", UtcDateTime, nullable=False),
    _one_of("source", WeatherSource),
)

# 日ごとの予報（FR-0027）
weather_daily: Final = Table(
    "weather_daily",
    metadata,
    Column("date", Date, primary_key=True),
    Column("source", Text, nullable=False),
    Column("temp_max_c", REAL),
    Column("temp_min_c", REAL),
    Column("weather_code", Integer),
    Column("precip_prob_max", Integer),
    Column("fetched_at", UtcDateTime, nullable=False),
    _one_of("source", WeatherSource),
    _within("precip_prob_max", PRECIP_PROB_RANGE),
)

# 天気の地域と取得元の設定（FR-0031）。1行だけ
weather_place: Final = Table(
    "weather_place",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("latitude", REAL, nullable=False),
    Column("longitude", REAL, nullable=False),
    # 気象庁の区域と地点（models.JmaPlace）。空なら Open-Meteo から取る
    Column("jma", JSON(none_as_null=True)),
    # 貼ったリンクと、場所の名前（models.WeatherPlace）
    Column("map_url", Text),
    Column("name", Text),
    CheckConstraint(column("id") == 1),
    _within("latitude", LATITUDE_RANGE),
    _within("longitude", LONGITUDE_RANGE),
)

# 体調記録（FR-0035）。1日1件
daily_conditions: Final = Table(
    "daily_conditions",
    metadata,
    Column("date", Date, primary_key=True),
    Column("condition", Text, nullable=False),
    Column("body_temp_c", REAL),
    Column("sleep_hours", REAL),
    Column("memo", Text),
    Column("updated_at", UtcDateTime, nullable=False),
    _one_of("condition", ConditionLevel),
    _within("body_temp_c", BODY_TEMP_RANGE_C),
    _within("sleep_hours", SLEEP_HOURS_RANGE),
    CheckConstraint(func.length(column("memo")) <= MEMO_MAX_LENGTH),
)

# 室内の値の日ごとの集計（DSN-0029）。値のある項目だけ1行
indoor_daily_stats: Final = Table(
    "indoor_daily_stats",
    metadata,
    Column("day", Date, primary_key=True),
    Column("metric", Text, primary_key=True),
    Column("samples", Integer, nullable=False),
    Column("value_sum", REAL, nullable=False),
    # 最小・最大の時刻は、同じ値なら最初に記録した時刻
    Column("min_value", REAL, nullable=False),
    Column("min_ts", UtcDateTime, nullable=False),
    Column("max_value", REAL, nullable=False),
    Column("max_ts", UtcDateTime, nullable=False),
    # 快適な範囲（FR-0065）を外れた記録の数
    Column("out_of_range", Integer, nullable=False),
    _one_of("metric", Metric),
    CheckConstraint(column("samples") > 0),
    CheckConstraint(column("out_of_range").between(0, column("samples"))),
)

# indoor_daily_stats を作ったときの前提（1行だけ）
indoor_daily_stats_basis: Final = Table(
    "indoor_daily_stats_basis",
    metadata,
    Column("id", Integer, primary_key=True, autoincrement=False),
    Column("basis", JSON, nullable=False),
    Column("built_at", UtcDateTime, nullable=False),
    CheckConstraint(column("id") == 1),
)
