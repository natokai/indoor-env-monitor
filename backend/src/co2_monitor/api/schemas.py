"""APIの入出力の型（DSN-0017）。画面側の TypeScript の型はここから生成される。"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Final, Self

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from co2_monitor.models import (
    BODY_TEMP_RANGE_C,
    CORRECTION_RANGES,
    IMPORT_INTERVAL_RANGE_MIN,
    MEMO_MAX_LENGTH,
    SLEEP_HOURS_RANGE,
    VALID_RANGES,
    ComfortRanges,
    ConditionLevel,
    DevicePairingErrorCode,
    ImportOutcome,
    IndoorCorrection,
    Metric,
    WeatherPlace,
    WeatherPlaceErrorCode,
    WeatherSource,
)

_WEATHER_SOURCE_DESCRIPTION = "取得元（weather_code の種類を決める）"
_WEATHER_CODE_DESCRIPTION = (
    "天気コード（source が jma なら気象庁の天気予報のコード、open_meteo なら WMO 天気コード）"
)


def _round_to_tenth(value: float | None) -> float | None:
    """保存する桁（小数1桁）に丸める。"""
    return round(value, 1) if value is not None else None


def _blank_to_none(value: str | None) -> str | None:
    if value is None:
        return None
    stripped = value.strip()
    return stripped or None


class _OutModel(BaseModel):
    """応答用。ドメインモデル（dataclass）から作れるようにする。"""

    model_config = ConfigDict(from_attributes=True)


class IndoorReadingOut(_OutModel):
    ts: dt.datetime = Field(description="測定時刻（bucket が 1h/1d のときは区切りの開始時刻）")
    co2_ppm: int | None = Field(description="CO2濃度[ppm]")
    temperature_c: float | None = Field(description="温度[℃]")
    humidity_pct: float | None = Field(description="相対湿度[%]")


class ValueAtOut(_OutModel):
    value: float = Field(description="値")
    ts: dt.datetime = Field(description="その値を記録した時刻（同じ値が何度もあれば最初の時刻）")


class MetricSummaryOut(_OutModel):
    average: float = Field(description="期間の平均（記録ごとの値の平均）")
    minimum: ValueAtOut = Field(description="最低")
    maximum: ValueAtOut = Field(description="最高")
    out_of_range_minutes: int = Field(
        description="快適な範囲（基準値の設定。FR-0065）を外れた時間[分]"
    )


class IndoorSummaryOut(_OutModel):
    co2_ppm: MetricSummaryOut | None = Field(description="CO2（記録がなければ null）")
    temperature_c: MetricSummaryOut | None = Field(description="温度（記録がなければ null）")
    humidity_pct: MetricSummaryOut | None = Field(description="湿度（記録がなければ null）")


class DifferenceSummaryOut(_OutModel):
    average: float = Field(description="期間の平均の差（区切りごとの「室内 − 外」の平均）")
    maximum: ValueAtOut = Field(
        description="差が最も大きい区切り（ts は区切りの開始時刻。同じ差なら最初の区切り）"
    )
    minimum: ValueAtOut = Field(
        description="差が最も小さい区切り（ts は区切りの開始時刻。同じ差なら最初の区切り）"
    )
    buckets: int = Field(description="室内と外の両方に値があった区切りの数")
    minutes: int = Field(description="その区切りのうち、期間に入っている時間[分]")


class OutdoorDifferenceOut(_OutModel):
    temperature_c: DifferenceSummaryOut | None = Field(
        description="温度の差[℃]（比べられる区切りがなければ null）"
    )
    humidity_pct: DifferenceSummaryOut | None = Field(
        description="相対湿度の差[%]（比べられる区切りがなければ null）"
    )


class OutdoorReadingOut(_OutModel):
    ts: dt.datetime = Field(description="観測時刻（bucket が 1h/1d のときは区切りの開始時刻）")
    temperature_c: float | None = Field(description="外気温[℃]")
    humidity_pct: float | None = Field(description="外の相対湿度[%]")


class WeatherCurrentOut(_OutModel):
    ts: dt.datetime = Field(description="観測時刻")
    source: WeatherSource = Field(description=_WEATHER_SOURCE_DESCRIPTION)
    temperature_c: float | None = Field(description="外気温[℃]")
    humidity_pct: float | None = Field(description="外の相対湿度[%]")
    weather_code: int | None = Field(description=_WEATHER_CODE_DESCRIPTION)
    fetched_at: dt.datetime = Field(description="取得した時刻")


class WeatherDailyOut(_OutModel):
    date: dt.date = Field(description="対象日")
    source: WeatherSource = Field(description=_WEATHER_SOURCE_DESCRIPTION)
    temp_max_c: float | None = Field(description="最高気温[℃]")
    temp_min_c: float | None = Field(description="最低気温[℃]")
    weather_code: int | None = Field(description=_WEATHER_CODE_DESCRIPTION)
    precip_prob_max: int | None = Field(
        description=(
            "最大降水確率[%]（source が jma なら、その日のうち予報に残っている時間帯の最大）"
        )
    )
    fetched_at: dt.datetime = Field(description="取得した時刻")


class WeatherLatestOut(_OutModel):
    current: WeatherCurrentOut | None = Field(description="最新の現在の天気")
    today: WeatherDailyOut | None = Field(description="今日の予報")


class DailyConditionIn(BaseModel):
    condition: ConditionLevel = Field(description="体調")
    body_temp_c: Annotated[
        float | None,
        Field(ge=BODY_TEMP_RANGE_C.minimum, le=BODY_TEMP_RANGE_C.maximum, description="体温[℃]"),
        AfterValidator(_round_to_tenth),
    ] = None
    sleep_hours: Annotated[
        float | None,
        Field(
            ge=SLEEP_HOURS_RANGE.minimum,
            le=SLEEP_HOURS_RANGE.maximum,
            description="睡眠時間[時間]",
        ),
        AfterValidator(_round_to_tenth),
    ] = None
    memo: Annotated[
        str | None,
        Field(max_length=MEMO_MAX_LENGTH, description="メモ"),
        AfterValidator(_blank_to_none),
    ] = None


class DailyConditionOut(_OutModel):
    date: dt.date
    condition: ConditionLevel
    body_temp_c: float | None
    sleep_hours: float | None
    memo: str | None
    updated_at: dt.datetime


class DeviceImportLogOut(_OutModel):
    ts: dt.datetime = Field(
        description="取り込みを終えた時刻（つながらなかった回は、あきらめた時刻）"
    )
    result: ImportOutcome = Field(description="ok：取り込めた / failed：端末につながらなかった")
    records_lost: bool = Field(
        description="取り込む前に端末の容量を超え、古い記録が上書きされていたら true"
    )


# Google マップのリンクの長さの上限（場所の名前が長いものでも収まる）
MAP_URL_MAX_LENGTH: Final = 4096


class WeatherPlaceIn(BaseModel):
    source: WeatherSource = Field(description="天気の取得元")
    map_url: str | None = Field(
        default=None,
        max_length=MAP_URL_MAX_LENGTH,
        description="地域を示す Google マップのリンク（省くと、取得元だけを変える）",
    )


class WeatherPlaceOut(BaseModel):
    source: WeatherSource = Field(description="天気の取得元")
    name: str | None = Field(description="場所の名前（例：東京都千代田区。分からなければ null）")
    map_url: str | None = Field(
        description="貼ったリンク（リンクを残さない版で設定した地域なら null）"
    )
    area_name: str | None = Field(description="予報の区域の名前（open_meteo なら null）")
    station_name: str | None = Field(description="観測の地点の名前（open_meteo なら null）")

    @classmethod
    def from_place(cls, place: WeatherPlace) -> Self:
        return cls(
            source=place.source,
            name=place.name,
            map_url=place.map_url,
            area_name=place.jma.area_name if place.jma else None,
            station_name=place.jma.station_name if place.jma else None,
        )


class DevicePairingOut(BaseModel):
    device_paired: bool = Field(description="端末に鍵を設定し、つながることを確かめた")


class DevicePairingErrorOut(BaseModel):
    detail: DevicePairingErrorCode = Field(description="鍵を設定できなかった理由")


class WeatherPlaceErrorOut(BaseModel):
    detail: WeatherPlaceErrorCode = Field(description="地域を変えられなかった理由")


_CO2_CORRECTION: Final = CORRECTION_RANGES[Metric.CO2]
_TEMPERATURE_CORRECTION: Final = CORRECTION_RANGES[Metric.TEMPERATURE]
_HUMIDITY_CORRECTION: Final = CORRECTION_RANGES[Metric.HUMIDITY]


class IndoorCorrectionIn(BaseModel):
    """端末の測定値に足す値。"""

    co2_ppm: int = Field(
        ge=_CO2_CORRECTION.minimum, le=_CO2_CORRECTION.maximum, description="CO2の補正[ppm]"
    )
    temperature_c: Annotated[
        float,
        Field(
            ge=_TEMPERATURE_CORRECTION.minimum,
            le=_TEMPERATURE_CORRECTION.maximum,
            allow_inf_nan=False,
            description="温度の補正[℃]（小数1桁）",
        ),
        AfterValidator(_round_to_tenth),
    ]
    humidity_pct: int = Field(
        ge=_HUMIDITY_CORRECTION.minimum,
        le=_HUMIDITY_CORRECTION.maximum,
        description="相対湿度の補正[%]",
    )

    def to_correction(self) -> IndoorCorrection:
        return IndoorCorrection(**self.model_dump())


class IndoorCorrectionOut(_OutModel):
    co2_ppm: int = Field(description="CO2の補正[ppm]")
    temperature_c: float = Field(description="温度の補正[℃]")
    humidity_pct: int = Field(description="相対湿度の補正[%]")


_CO2_VALID: Final = VALID_RANGES[Metric.CO2]
_TEMPERATURE_VALID: Final = VALID_RANGES[Metric.TEMPERATURE]
_HUMIDITY_VALID: Final = VALID_RANGES[Metric.HUMIDITY]

_TemperatureBound = Annotated[
    float,
    Field(ge=_TEMPERATURE_VALID.minimum, le=_TEMPERATURE_VALID.maximum, allow_inf_nan=False),
    AfterValidator(_round_to_tenth),
]
_HumidityBound = Annotated[int, Field(ge=_HUMIDITY_VALID.minimum, le=_HUMIDITY_VALID.maximum)]


class ComfortRangesIn(BaseModel):
    """快適とみなす範囲。ちょうど上限・下限の値は、範囲の中とする。"""

    co2_max_ppm: int = Field(
        ge=_CO2_VALID.minimum, le=_CO2_VALID.maximum, description="CO2の上限[ppm]"
    )
    temperature_min_c: _TemperatureBound = Field(description="温度の下限[℃]（小数1桁）")
    temperature_max_c: _TemperatureBound = Field(description="温度の上限[℃]（小数1桁）")
    humidity_min_pct: _HumidityBound = Field(description="相対湿度の下限[%]")
    humidity_max_pct: _HumidityBound = Field(description="相対湿度の上限[%]")

    @model_validator(mode="after")
    def _check_order(self) -> Self:
        self.to_ranges()  # 下限が上限より小さくなければ ValueError
        return self

    def to_ranges(self) -> ComfortRanges:
        return ComfortRanges(**self.model_dump())


class ComfortRangesOut(_OutModel):
    co2_max_ppm: int = Field(description="CO2の上限[ppm]")
    temperature_min_c: float = Field(description="温度の下限[℃]")
    temperature_max_c: float = Field(description="温度の上限[℃]")
    humidity_min_pct: int = Field(description="相対湿度の下限[%]")
    humidity_max_pct: int = Field(description="相対湿度の上限[%]")


class ImportInterval(BaseModel):
    interval_min: int = Field(
        ge=IMPORT_INTERVAL_RANGE_MIN.minimum,
        le=IMPORT_INTERVAL_RANGE_MIN.maximum,
        description="端末から自動で取り込む間隔[分]",
    )


class DisplaySettingsOut(BaseModel):
    comfort_ranges: ComfortRangesOut = Field(
        description="快適とみなす範囲（設定していなければ、既定の値）"
    )
    condition_auto_fill_since: dt.date | None = Field(
        description="体調の自動の記録（FR-0041・FR-0042）を始めた日。自動では記録しないときは null"
    )
    device_paired: bool = Field(
        description="端末につなぐ鍵があるか（false なら、画面の「端末の準備」がまだ）"
    )
    import_interval_min: int = Field(
        description="端末から自動で取り込む間隔[分]（設定していなければ、既定の値）"
    )
    indoor_correction: IndoorCorrectionOut = Field(
        description="端末の測定値に足す補正（設定していなければ、すべて 0）"
    )
    weather_place: WeatherPlaceOut | None = Field(
        description="天気の地域と取得元（まだ設定していなければ null）"
    )
