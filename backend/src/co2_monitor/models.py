"""ドメインモデル。DBの行・端末の状態・天気を表す。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Final


class Metric(StrEnum):
    """室内の測定項目。値は indoor_readings の列名と一致させる。"""

    CO2 = "co2_ppm"
    TEMPERATURE = "temperature_c"
    HUMIDITY = "humidity_pct"


@dataclass(frozen=True, slots=True)
class ValueRange:
    minimum: float
    maximum: float

    def contains(self, value: float) -> bool:
        return self.minimum <= value <= self.maximum


# 保存してよい値の範囲（FR-0025）。基準値に入力できる範囲（FR-0065）も同じ。
# schema.py の CHECK 制約にも使う
# 画面の frontend/src/lib/metrics.ts と同じ値にする
VALID_RANGES: Final[Mapping[Metric, ValueRange]] = {
    Metric.CO2: ValueRange(0, 40_000),
    Metric.TEMPERATURE: ValueRange(-10, 60),
    Metric.HUMIDITY: ValueRange(0, 100),
}
# 測定値の補正に入力できる範囲（FR-0063）。画面の frontend/src/lib/correction.ts と同じ値にする
CORRECTION_RANGES: Final[Mapping[Metric, ValueRange]] = {
    Metric.CO2: ValueRange(-1_000, 1_000),
    Metric.TEMPERATURE: ValueRange(-10, 10),
    Metric.HUMIDITY: ValueRange(-30, 30),
}
# 端末から自動で取り込む間隔[分]（FR-0067）。
# 画面の frontend/src/lib/importInterval.ts と同じ値にする
IMPORT_INTERVAL_RANGE_MIN: Final = ValueRange(1, 60)
DEFAULT_IMPORT_INTERVAL_MIN: Final = 10
PRECIP_PROB_RANGE: Final = ValueRange(0, 100)
LATITUDE_RANGE: Final = ValueRange(-90, 90)
LONGITUDE_RANGE: Final = ValueRange(-180, 180)

# 体調記録に入力できる範囲（FR-0035）。画面の frontend/src/lib/conditions.ts と同じ値にする
BODY_TEMP_RANGE_C: Final = ValueRange(34, 42)
SLEEP_HOURS_RANGE: Final = ValueRange(0, 24)
MEMO_MAX_LENGTH: Final = 500


@dataclass(frozen=True, slots=True)
class ComfortRange:
    """1つの項目の快適な範囲（FR-0065）。CO2 は上限だけ。"""

    minimum: float | None
    maximum: float


@dataclass(frozen=True, slots=True)
class ComfortRanges:
    """基準値の設定（FR-0065）。既定は建築物環境衛生管理基準の値（DSN-0009）。"""

    co2_max_ppm: int = 1_000
    temperature_min_c: float = 18.0
    temperature_max_c: float = 28.0
    humidity_min_pct: int = 40
    humidity_max_pct: int = 70

    def __post_init__(self) -> None:
        if self.temperature_min_c >= self.temperature_max_c:
            raise ValueError("temperature minimum must be below its maximum")
        if self.humidity_min_pct >= self.humidity_max_pct:
            raise ValueError("humidity minimum must be below its maximum")

    def of(self, metric: Metric) -> ComfortRange:
        match metric:
            case Metric.CO2:
                return ComfortRange(None, self.co2_max_ppm)
            case Metric.TEMPERATURE:
                return ComfortRange(self.temperature_min_c, self.temperature_max_c)
            case Metric.HUMIDITY:
                return ComfortRange(self.humidity_min_pct, self.humidity_max_pct)


@dataclass(frozen=True, slots=True)
class ValueAt:
    """値と、その値を記録した時刻。"""

    value: float
    ts: dt.datetime


@dataclass(frozen=True, slots=True)
class MetricAggregate:
    """1つの項目の、ある区間の室内値の集計。区間をまたいで合算できる形で持つ。"""

    samples: int  # 値のある記録の数
    value_sum: float
    minimum: ValueAt  # 同じ値が何度あれば、最初に記録した時刻
    maximum: ValueAt
    out_of_range: int  # 快適な範囲を外れた記録の数

    def merge(self, other: MetricAggregate) -> MetricAggregate:
        return MetricAggregate(
            samples=self.samples + other.samples,
            value_sum=self.value_sum + other.value_sum,
            minimum=_pick(self.minimum, other.minimum, lower=True),
            maximum=_pick(self.maximum, other.maximum, lower=False),
            out_of_range=self.out_of_range + other.out_of_range,
        )

    def to_summary(self, record_interval_min: int) -> MetricSummary:
        return MetricSummary(
            average=self.value_sum / self.samples,
            minimum=self.minimum,
            maximum=self.maximum,
            out_of_range_minutes=self.out_of_range * record_interval_min,
        )


def _pick(a: ValueAt, b: ValueAt, *, lower: bool) -> ValueAt:
    """小さい方（lower=False なら大きい方）。同じ値なら早い時刻の方。"""
    if a.value == b.value:
        return a if a.ts <= b.ts else b
    return a if (a.value < b.value) == lower else b


@dataclass(frozen=True, slots=True)
class MetricSummary:
    """推移の数値（FR-0052）：期間の平均・最高・最低・快適な範囲を外れた時間。"""

    average: float
    minimum: ValueAt
    maximum: ValueAt
    out_of_range_minutes: int


@dataclass(frozen=True, slots=True)
class IndoorSummary:
    """期間の室内値の数値（項目ごと。記録がなければ None）。"""

    co2_ppm: MetricSummary | None
    temperature_c: MetricSummary | None
    humidity_pct: MetricSummary | None


@dataclass(frozen=True, slots=True)
class IndoorReading:
    """室内の値1行（indoor_readings）。届かなかった値は None。

    ts_estimated：時刻が分からなかった起動中の記録で、日時を推定した（DSN-0064）。
    """

    ts: dt.datetime
    co2_ppm: int | None
    temperature_c: float | None
    humidity_pct: float | None
    ts_estimated: bool = False


@dataclass(frozen=True, slots=True)
class IndoorCorrection:
    """端末の測定値に足す補正（FR-0063）。0 なら補正しない。"""

    co2_ppm: int = 0
    temperature_c: float = 0.0
    humidity_pct: int = 0

    def amount(self, metric: Metric) -> float:
        match metric:
            case Metric.CO2:
                return self.co2_ppm
            case Metric.TEMPERATURE:
                return self.temperature_c
            case Metric.HUMIDITY:
                return self.humidity_pct


@dataclass(frozen=True, slots=True)
class BootAnchor:
    """端末の1回の起動の開始時刻（device_boots）。exact=False は推定（DSN-0064）。"""

    boot: int
    start: dt.datetime
    exact: bool


class Bucket(StrEnum):
    """推移の粒度（FR-0051。室内の値と外の天気）。"""

    RAW = "raw"
    HOUR = "1h"
    DAY = "1d"


class WeatherSource(StrEnum):
    """天気の取得元（DSN-0070）。値は API と、DB の source 列に使う。

    天気コード（weather_code）の種類は取得元で決まる。
    jma：気象庁の天気予報のコード（100＝晴 など）、open_meteo：WMO 天気コード。
    """

    JMA = "jma"
    OPEN_METEO = "open_meteo"


@dataclass(frozen=True, slots=True)
class GeoPoint:
    """地図の上の場所[度]。"""

    latitude: float
    longitude: float


@dataclass(frozen=True, slots=True)
class MapLocation:
    """地図のリンクが指す場所。"""

    point: GeoPoint
    url: str | None  # 貼ったリンク（リンクを残さない版で設定した地域なら None）
    label: str | None  # 市区町村が分からないときに使う名前


@dataclass(frozen=True, slots=True)
class JmaPlace:
    """気象庁から天気を取る区域と地点（DSN-0081）。"""

    office_code: str  # 府県予報区（天気予報の JSON のファイル名）
    area_code: str  # 一次細分区域（天気・降水確率）
    forecast_temp_code: str  # 予報の気温の地点（最高・最低気温）
    amedas_code: str  # アメダスの地点（実測の気温・湿度）
    area_name: str  # 予報の区域の名前（例：東京都 東京地方）
    station_name: str  # アメダスの地点の名前（例：東京）


@dataclass(frozen=True, slots=True)
class WeatherPlace:
    """天気の地域と取得元の設定（FR-0031）。jma があれば気象庁、なければ Open-Meteo から取る。"""

    point: GeoPoint
    jma: JmaPlace | None
    map_url: str | None = None  # 貼ったリンク
    name: str | None = None  # 場所の名前（例：東京都千代田区）。分からなければ None

    @property
    def source(self) -> WeatherSource:
        return WeatherSource.OPEN_METEO if self.jma is None else WeatherSource.JMA


class WeatherPlaceErrorCode(StrEnum):
    """天気の地域を変えられなかった理由。画面が、この値ごとの案内を出す。"""

    LINK_REQUIRED = "link_required"  # まだ地域がないのに、リンクがない
    UNSUPPORTED_LINK = "unsupported_link"  # Google マップのリンクでない
    NO_COORDINATES = "no_coordinates"  # リンクから座標を読み取れない
    OUTSIDE_JAPAN = "outside_japan"  # 気象庁の予報区域の外
    UNAVAILABLE = "unavailable"  # 通信できない、または応答の形式が想定と違う


class WeatherPlaceError(Exception):
    def __init__(self, code: WeatherPlaceErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


class DevicePairingErrorCode(StrEnum):
    """端末に鍵を設定できなかった理由（DSN-0018）。画面が、この値ごとの案内を出す。"""

    UNREACHABLE = "unreachable"  # 端末につながらない
    KEY_MISMATCH = "key_mismatch"  # 端末に、別の鍵が入っている
    WINDOW_CLOSED = "window_closed"  # 鍵を設定できる時間が過ぎた


class DevicePairingError(Exception):
    def __init__(self, code: DevicePairingErrorCode) -> None:
        super().__init__(code.value)
        self.code = code


@dataclass(frozen=True, slots=True)
class WeatherCurrent:
    """外の現在の天気（weather_current）。"""

    ts: dt.datetime
    source: WeatherSource
    temperature_c: float | None
    humidity_pct: float | None
    weather_code: int | None
    fetched_at: dt.datetime


@dataclass(frozen=True, slots=True)
class OutdoorReading:
    """外気温・湿度の推移の1点（観測、または区切りごとの平均）。"""

    ts: dt.datetime
    temperature_c: float | None
    humidity_pct: float | None


@dataclass(frozen=True, slots=True)
class DifferenceSummary:
    """期間の「室内 − 外」（DSN-0033）。区切り（1時間・1日）ごとの平均どうしの差から求める。

    maximum・minimum の ts は区切りの開始時刻（同じ差が何度もあれば最初の区切り）。
    """

    average: float
    maximum: ValueAt
    minimum: ValueAt
    buckets: int  # 室内と外の両方に値があった区切りの数
    minutes: int  # その区切りのうち、期間に入っている時間[分]（両端の区切りは途中まで）


@dataclass(frozen=True, slots=True)
class OutdoorDifference:
    """期間の室内と外の差（項目ごと。比べられる区切りがなければ None）。CO2 は外の値がない。"""

    temperature_c: DifferenceSummary | None
    humidity_pct: DifferenceSummary | None


@dataclass(frozen=True, slots=True)
class WeatherDaily:
    """その日の予報（weather_daily）。"""

    date: dt.date
    source: WeatherSource
    temp_max_c: float | None
    temp_min_c: float | None
    weather_code: int | None
    precip_prob_max: int | None
    fetched_at: dt.datetime


@dataclass(frozen=True, slots=True)
class WeatherSnapshot:
    """1つの取得元からの1回分の取得結果。

    daily：今日からの日ごとの予報（Open-Meteo は今日だけ、気象庁は明日・明後日も）。
    """

    current: WeatherCurrent
    daily: tuple[WeatherDaily, ...]


class ConditionLevel(StrEnum):
    """体調（良い／普通／悪い）。"""

    GOOD = "good"
    NORMAL = "normal"
    BAD = "bad"


@dataclass(frozen=True, slots=True)
class ConditionDetails:
    """体調記録の体温・睡眠時間・メモ。空欄を埋める元（FR-0042）として、項目ごとに最後の値を持つ。"""

    body_temp_c: float | None = None
    sleep_hours: float | None = None
    memo: str | None = None

    def updated_by(self, entry: ConditionEntry) -> ConditionDetails:
        """entry の値のある項目だけを entry の値にしたもの（日付順に見て、最後の値を追う）。"""
        return ConditionDetails(
            body_temp_c=_first_value(entry.body_temp_c, self.body_temp_c),
            sleep_hours=_first_value(entry.sleep_hours, self.sleep_hours),
            memo=_first_value(entry.memo, self.memo),
        )


def _first_value[T](value: T | None, fallback: T | None) -> T | None:
    return value if value is not None else fallback


@dataclass(frozen=True, slots=True)
class ConditionEntry:
    """1日分の体調記録の中身（保存するときの形。FR-0035）。"""

    date: dt.date
    condition: ConditionLevel
    body_temp_c: float | None
    sleep_hours: float | None
    memo: str | None

    def carried_to(self, date: dt.date) -> ConditionEntry:
        """記録のない日 date に入れる記録（FR-0041）。

        体調は前の日に関係なく「普通」にし、体温・睡眠・メモはそのまま引き継ぐ。
        """
        return replace(self, date=date, condition=ConditionLevel.NORMAL)

    def with_blanks_filled(self, latest: ConditionDetails) -> ConditionEntry:
        """空の体温・睡眠時間・メモを latest の値で埋めたもの（FR-0042）。

        値のある項目と体調は変えない。
        """
        return replace(
            self,
            body_temp_c=_first_value(self.body_temp_c, latest.body_temp_c),
            sleep_hours=_first_value(self.sleep_hours, latest.sleep_hours),
            memo=_first_value(self.memo, latest.memo),
        )


@dataclass(frozen=True, slots=True)
class DailyCondition:
    """体調記録1件（daily_conditions）。"""

    date: dt.date
    condition: ConditionLevel
    body_temp_c: float | None
    sleep_hours: float | None
    memo: str | None
    updated_at: dt.datetime

    @property
    def entry(self) -> ConditionEntry:
        return ConditionEntry(
            date=self.date,
            condition=self.condition,
            body_temp_c=self.body_temp_c,
            sleep_hours=self.sleep_hours,
            memo=self.memo,
        )


class ImportOutcome(StrEnum):
    """取り込みの結果（device_imports.result）。"""

    OK = "ok"
    FAILED = "failed"  # 端末につながらなかった


@dataclass(frozen=True, slots=True)
class DeviceImportLog:
    """取り込みの履歴1件（device_imports。FR-0026）。"""

    ts: dt.datetime  # 取り込みを終えた時刻（つながらなかった回は、あきらめた時刻）
    result: ImportOutcome
    readings: int  # 読み出した測定値の行数（FAILED は 0）
    estimated: int  # そのうち日時を推定した行数
    records_lost: bool  # 取り込む前に端末の容量を超え、古い記録が上書きされていた

    @classmethod
    def failed(cls, ts: dt.datetime) -> DeviceImportLog:
        return cls(ts=ts, result=ImportOutcome.FAILED, readings=0, estimated=0, records_lost=False)
