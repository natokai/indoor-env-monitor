"""気象庁の天気予報・アメダスの JSON（DSN-0072）。

気象庁ホームページが画面の表示に使っている JSON で、正式に公開された API ではない。
形式が想定と違ったら WeatherFetchError にする（次の周期で再取得する）。

- 現在の天気：気温・湿度はアメダスの実測。天気は、観測した日の天気予報の天気
  （アメダスには天気の観測がないため）
- 日ごとの予報：府県天気予報（3日分）の、一次細分区域の天気・降水確率と、
  予報の気温の地点の最高・最低気温。今日以降の日付だけを返す
- 過去の観測：アメダスの3時間ごとのファイルから、止まっていた間の観測をさかのぼって返す
  （気象庁に残っていないファイルは飛ばす）
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Final

import httpx

from co2_monitor.integrations.json_values import (
    as_mapping,
    as_number,
    as_sequence,
    as_str,
    decode_json,
    get_json,
)
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import (
    OutdoorReading,
    WeatherCurrent,
    WeatherDaily,
    WeatherSnapshot,
    WeatherSource,
)

logger = logging.getLogger(__name__)

FORECAST_URL_TEMPLATE: Final = (
    "https://www.jma.go.jp/bosai/forecast/data/forecast/{office_code}.json"
)
AMEDAS_LATEST_TIME_URL: Final = "https://www.jma.go.jp/bosai/amedas/data/latest_time.txt"
AMEDAS_POINT_URL_TEMPLATE: Final = (
    "https://www.jma.go.jp/bosai/amedas/data/point/{amedas_code}/{block}.json"
)

# 気象庁の日時・日付は日本時間
JST: Final = dt.timezone(dt.timedelta(hours=9), "JST")

# アメダスの地点ごとの JSON は3時間ごとのファイルに分かれる
# （ファイル名は YYYYMMDD_HH。HH は 00・03・…・21）
AMEDAS_BLOCK_HOURS: Final = 3
# アメダスの観測の間隔
AMEDAS_INTERVAL: Final = dt.timedelta(minutes=10)
# アメダスの観測時刻（ファイルの中のキー）の形
AMEDAS_TIME_FORMAT: Final = "%Y%m%d%H%M%S"
# アメダスの値は [値, 品質フラグ]。気象庁の画面と同じく、0（正常）と 1（準正常）だけを使う
AMEDAS_USABLE_QUALITY: Final = frozenset({0, 1})

# 府県天気予報の気温の時刻：0時＝朝の最低気温、9時＝日中の最高気温。
# 5時・11時の発表は「今日の日中の最高・明日の朝の最低・明日の日中の最高」、
# 17時の発表は「明日の朝の最低・明日の日中の最高」を出す。5時・11時の発表で
# 発表日の0時に入る値は朝の最低気温ではないので、最低気温は発表日の翌日以降の0時の値だけを使う
_MIN_TEMP_HOUR: Final = 0
_MAX_TEMP_HOUR: Final = 9

_PRECIP_PROB_RANGE: Final = range(101)


@dataclass(frozen=True, slots=True)
class JmaForecast:
    """府県天気予報（3日分）を日付ごとにまとめたもの。その発表にない日付・項目は入らない。"""

    weather_codes: Mapping[dt.date, int]
    # その日の時間帯（6時間ごと）のうち、この発表に残っているものの最大
    precip_prob_max: Mapping[dt.date, int]
    temp_max_c: Mapping[dt.date, float]
    temp_min_c: Mapping[dt.date, float]


class JmaClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        office_code: str,
        area_code: str,
        forecast_temp_code: str,
        amedas_code: str,
    ) -> None:
        self._http = http
        self._forecast_url = FORECAST_URL_TEMPLATE.format(office_code=office_code)
        self._area_code = area_code
        self._forecast_temp_code = forecast_temp_code
        self._amedas_code = amedas_code

    async def fetch(self) -> WeatherSnapshot:
        """天気予報とアメダスの最新の観測を取得する。

        Raises:
            httpx.HTTPError: 通信に失敗した、またはエラー応答だった
            WeatherFetchError: 応答の形式が想定と違った
        """
        forecast = parse_forecast(
            await get_json(self._http, self._forecast_url),
            area_code=self._area_code,
            forecast_temp_code=self._forecast_temp_code,
        )
        latest = parse_latest_time(await self._get_text(AMEDAS_LATEST_TIME_URL))
        observation = parse_amedas_point(
            await get_json(self._http, amedas_point_url(self._amedas_code, latest)), latest=latest
        )
        return build_snapshot(forecast, observation, fetched_at=dt.datetime.now(dt.UTC))

    @property
    def source(self) -> WeatherSource:
        return WeatherSource.JMA

    @property
    def observation_interval(self) -> dt.timedelta:
        return AMEDAS_INTERVAL

    async def fetch_observations(
        self, after: dt.datetime, before: dt.datetime
    ) -> list[OutdoorReading]:
        """after より後、before より前のアメダスの観測（時刻順）。

        3時間ごとのファイルを古い順に読む。気象庁に残っていないファイル（4xx の応答）は飛ばす。

        Raises:
            httpx.HTTPError: 通信に失敗した、またはサーバーのエラー応答（5xx）だった
            WeatherFetchError: 応答の形式が想定と違った
        """
        readings: list[OutdoorReading] = []
        for block in amedas_blocks_between(after, before):
            response = await self._http.get(amedas_point_url(self._amedas_code, block))
            if response.is_client_error:
                logger.info(
                    "AMeDAS file from %s is not available (HTTP %d)",
                    block.isoformat(),
                    response.status_code,
                )
                continue
            response.raise_for_status()
            readings.extend(
                reading
                for reading in parse_amedas_block(decode_json(response))
                if after < reading.ts < before
            )
        return readings

    async def _get_text(self, url: str) -> str:
        response = await self._http.get(url)
        response.raise_for_status()
        return response.text


def build_snapshot(
    forecast: JmaForecast, observation: OutdoorReading, *, fetched_at: dt.datetime
) -> WeatherSnapshot:
    """観測と予報を1回分の取得結果にする。予報は取得した日（日本時間）以降の日付だけにする。"""
    today = fetched_at.astimezone(JST).date()
    current = WeatherCurrent(
        ts=observation.ts,
        source=WeatherSource.JMA,
        temperature_c=observation.temperature_c,
        humidity_pct=observation.humidity_pct,
        weather_code=forecast.weather_codes.get(observation.ts.astimezone(JST).date()),
        fetched_at=fetched_at,
    )
    dates = sorted(
        {
            *forecast.weather_codes,
            *forecast.precip_prob_max,
            *forecast.temp_max_c,
            *forecast.temp_min_c,
        }
    )
    daily = tuple(
        WeatherDaily(
            date=date,
            source=WeatherSource.JMA,
            temp_max_c=forecast.temp_max_c.get(date),
            temp_min_c=forecast.temp_min_c.get(date),
            weather_code=forecast.weather_codes.get(date),
            precip_prob_max=forecast.precip_prob_max.get(date),
            fetched_at=fetched_at,
        )
        for date in dates
        if date >= today
    )
    return WeatherSnapshot(current=current, daily=daily)


# --- 天気予報 -------------------------------------------------------------------


def parse_forecast(payload: object, *, area_code: str, forecast_temp_code: str) -> JmaForecast:
    """府県天気予報の JSON（配列の先頭が3日分、2つ目が週間）から、3日分を解釈する。"""
    try:
        report = as_mapping(as_sequence(payload)[0])
        report_date = _parse_time(report["reportDatetime"]).date()
        series_list = as_sequence(report["timeSeries"])

        weather_codes: dict[dt.date, int] = {}
        for time, value in _series_values(series_list, "weatherCodes", area_code):
            if value:
                weather_codes[time.date()] = int(value)

        precip_prob_max: dict[dt.date, int] = {}
        for time, value in _series_values(series_list, "pops", area_code):
            if value:
                pop = int(value)
                if pop not in _PRECIP_PROB_RANGE:
                    raise ValueError(f"precipitation probability out of range: {pop}")
                precip_prob_max[time.date()] = max(pop, precip_prob_max.get(time.date(), pop))

        temp_max_c: dict[dt.date, float] = {}
        temp_min_c: dict[dt.date, float] = {}
        for time, value in _series_values(series_list, "temps", forecast_temp_code):
            if not value:
                continue
            if time.hour == _MAX_TEMP_HOUR:
                temp_max_c[time.date()] = float(value)
            elif time.hour == _MIN_TEMP_HOUR and time.date() > report_date:
                temp_min_c[time.date()] = float(value)
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherFetchError(f"unexpected JMA forecast response: {exc!r}") from exc

    return JmaForecast(
        weather_codes=weather_codes,
        precip_prob_max=precip_prob_max,
        temp_max_c=temp_max_c,
        temp_min_c=temp_min_c,
    )


def _series_values(
    series_list: Sequence[object], key: str, code: str
) -> list[tuple[dt.datetime, str]]:
    """key（weatherCodes・pops・temps）を持つ時系列から、区域・地点 code の値を返す。

    戻り値は (日本時間の時刻, 値) の並び。
    """
    for series_item in series_list:
        series = as_mapping(series_item)
        for area_item in as_sequence(series["areas"]):
            area = as_mapping(area_item)
            if key in area and as_mapping(area["area"])["code"] == code:
                times = [_parse_time(t) for t in as_sequence(series["timeDefines"])]
                values = [as_str(v) for v in as_sequence(area[key])]
                return list(zip(times, values, strict=True))
    raise WeatherFetchError(
        f"no {key} for the weather place in the JMA forecast; set the weather place again"
    )


def _parse_time(value: object) -> dt.datetime:
    time = dt.datetime.fromisoformat(as_str(value))
    if time.tzinfo is None:
        raise ValueError(f"time without offset: {value!r}")
    return time.astimezone(JST)


# --- アメダス -------------------------------------------------------------------


def parse_latest_time(text: str) -> dt.datetime:
    """全国のアメダスの最新の観測時刻（latest_time.txt）。"""
    try:
        return _parse_time(text.strip())
    except ValueError as exc:
        raise WeatherFetchError(f"unexpected AMeDAS latest time: {text!r}") from exc


def amedas_block_start(ts: dt.datetime) -> dt.datetime:
    """ts を含む3時間分のファイルの始まり（日本時間の 0・3・…・21 時）。"""
    local = ts.astimezone(JST)
    return local.replace(
        hour=local.hour - local.hour % AMEDAS_BLOCK_HOURS, minute=0, second=0, microsecond=0
    )


def amedas_blocks_between(after: dt.datetime, before: dt.datetime) -> list[dt.datetime]:
    """after より後、before より前の観測（10分ごと）を含むファイルの始まり（古い順）。"""
    first = after + AMEDAS_INTERVAL
    last = before - AMEDAS_INTERVAL
    if first > last:
        return []
    blocks: list[dt.datetime] = []
    block = amedas_block_start(first)
    while block <= last:
        blocks.append(block)
        block += dt.timedelta(hours=AMEDAS_BLOCK_HOURS)
    return blocks


def amedas_point_url(amedas_code: str, ts: dt.datetime) -> str:
    """ts を含む3時間分の、地点ごとの JSON の URL。"""
    block = f"{amedas_block_start(ts):%Y%m%d_%H}"
    return AMEDAS_POINT_URL_TEMPLATE.format(amedas_code=amedas_code, block=block)


def parse_amedas_block(payload: object) -> list[OutdoorReading]:
    """地点ごとの JSON（3時間分）の観測を時刻順に返す。観測していない・使えない値は None。"""
    try:
        readings = [
            OutdoorReading(
                ts=dt.datetime.strptime(key, AMEDAS_TIME_FORMAT).replace(tzinfo=JST),
                temperature_c=_amedas_value(as_mapping(value).get("temp")),
                humidity_pct=_amedas_value(as_mapping(value).get("humidity")),
            )
            for key, value in as_mapping(payload).items()
        ]
    except (TypeError, ValueError) as exc:
        raise WeatherFetchError(f"unexpected AMeDAS response: {exc!r}") from exc
    return sorted(readings, key=lambda reading: reading.ts)


def parse_amedas_point(payload: object, *, latest: dt.datetime) -> OutdoorReading:
    """地点ごとの JSON から、latest 以前で最も新しい観測を取り出す。

    地点によっては最新の時刻の観測がまだ届いていないので、その前の観測を使う。
    """
    candidates = [reading for reading in parse_amedas_block(payload) if reading.ts <= latest]
    if not candidates:
        raise WeatherFetchError(f"no AMeDAS observation at or before {latest.isoformat()}")
    return candidates[-1]


def _amedas_value(item: object) -> float | None:
    """[値, 品質フラグ] を値にする。その地点で観測していない・使えない値は None。"""
    if item is None:
        return None
    value, quality = as_sequence(item)
    if value is None or quality not in AMEDAS_USABLE_QUALITY:
        return None
    return as_number(value)
