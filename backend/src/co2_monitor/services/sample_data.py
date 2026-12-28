"""見本モード（DSN-0112 / FR-0070）の値。どれも計算で作った架空のもので、実際の観測や予報ではない。

どの関数も、同じ時刻には同じ値を返す。時間がたっても、続きを足すだけで済む。
"""

from __future__ import annotations

import datetime as dt
import math
from collections.abc import Iterator
from functools import lru_cache
from itertools import pairwise
from random import Random
from typing import Final
from zoneinfo import ZoneInfo

from co2_monitor.models import (
    ConditionEntry,
    ConditionLevel,
    GeoPoint,
    IndoorReading,
    JmaPlace,
    WeatherCurrent,
    WeatherDaily,
    WeatherPlace,
    WeatherSource,
)

WEATHER_INTERVAL: Final = dt.timedelta(minutes=10)

SAMPLE_PLACE: Final = WeatherPlace(
    point=GeoPoint(latitude=35.681, longitude=139.767),
    jma=JmaPlace(
        office_code="130000",
        area_code="130010",
        forecast_temp_code="44132",
        amedas_code="44132",
        area_name="東京都 東京地方",
        station_name="東京",
    ),
    name="東京都千代田区（見本）",
)

_ONE_DAY: Final = dt.timedelta(days=1)
_MINUTE: Final = dt.timedelta(minutes=1)
_COLDEST_DAY: Final = 25  # 1年でいちばん寒い日（1月25日ごろ）
_COLDEST_HOUR: Final = 5
# 気象庁の天気コード：晴、晴時々曇、曇、雨
_WEATHER_CODES: Final = (100, 101, 200, 300)
_WEATHER_WEIGHTS: Final = (4, 3, 2, 1)
_RAIN: Final = 300
_MEMOS: Final = (
    "よく眠れた",
    "少し頭が重い",
    "寝る前に換気した",
    "部屋が乾燥していた",
    "散歩に出た",
    "夜ふかしした",
)

# 部屋の CO2 の1日（時、おおよその ppm）。寝ている間に上がり、朝の換気と外出で下がる
_WEEKDAY_CO2: Final = (
    *((3, 960), (6.5, 1130), (7, 1060), (7.5, 560), (8.5, 720), (12, 460), (18, 430)),
    *((19.5, 760), (21, 940), (21.3, 600)),
)
_HOLIDAY_CO2: Final = (
    *((3, 940), (8, 1160), (8.5, 580), (11, 820), (13, 980), (13.4, 560), (17, 860)),
    *((19.5, 1050), (20, 610)),
)
_MIDNIGHT_CO2: Final = 780


def _random(day: dt.date, purpose: str) -> Random:
    return Random(f"{purpose}-{day.isoformat()}")


def _season(day: dt.date) -> float:
    """-1（真冬）〜 1（真夏）。"""
    return -math.cos(2 * math.pi * (day.timetuple().tm_yday - _COLDEST_DAY) / 365.25)


@lru_cache(maxsize=512)
def _day_weather(day: dt.date) -> tuple[int, float]:
    """その日の天気コードと、平年からの気温の差[℃]。"""
    random = _random(day, "weather")
    return random.choices(_WEATHER_CODES, _WEATHER_WEIGHTS)[0], random.uniform(-2.5, 2.5)


@lru_cache(maxsize=512)
def _co2_curve(day: dt.date) -> tuple[tuple[float, float], ...]:
    """その日の CO2 の折れ線（時、ppm）。次の日の0時につながる。"""
    points = _HOLIDAY_CO2 if day.weekday() >= 5 else _WEEKDAY_CO2
    random = _random(day, "co2")
    shift = random.uniform(-0.25, 0.25)
    middle = [(hour + shift, ppm * random.uniform(0.9, 1.1)) for hour, ppm in points]
    return ((0.0, _midnight_co2(day)), *middle, (24.0, _midnight_co2(day + _ONE_DAY)))


def _midnight_co2(day: dt.date) -> float:
    return _MIDNIGHT_CO2 * _random(day, "midnight").uniform(0.9, 1.1)


def _interpolate(points: tuple[tuple[float, float], ...], x: float) -> float:
    for (x0, y0), (x1, y1) in pairwise(points):
        if x <= x1:
            return y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return points[-1][1]


def _ripple(minutes: float) -> float:
    """-1〜1 の細かな揺れ。周期の違う波を重ねて、くり返しに見えないようにする。"""
    return (math.sin(minutes / 3.7) + math.sin(minutes / 11.3) + math.sin(minutes / 1.9 + 1)) / 3


def _outdoor_temperature(day: dt.date, hour: float) -> float:
    """日が変わるところで急に変わらないように、前後の日の差を1日かけてつなぐ。"""
    today, tomorrow = _day_weather(day)[1], _day_weather(day + _ONE_DAY)[1]
    anomaly = today + (tomorrow - today) * hour / 24
    daily = -4.0 * math.cos(2 * math.pi * (hour - _COLDEST_HOUR) / 24)
    return 16.0 + 11.0 * _season(day) + anomaly + daily


def _local(ts: dt.datetime, zone: ZoneInfo) -> tuple[dt.date, float]:
    local = ts.astimezone(zone)
    return local.date(), local.hour + local.minute / 60


def indoor_reading(ts: dt.datetime, zone: ZoneInfo) -> IndoorReading:
    day, hour = _local(ts, zone)
    minutes = ts.timestamp() / 60
    season = _season(day)
    outdoor = _outdoor_temperature(day, hour)
    warmth = 1.3 * math.sin(2 * math.pi * (hour - 11) / 24)
    temperature = 22.8 + 2.0 * season + warmth + 0.12 * (outdoor - 16.0 - 11.0 * season)
    humidity = 51.0 + 11.0 * season - 2.5 * warmth + 3.0 * math.sin(minutes / 1700)
    return IndoorReading(
        ts=ts,
        co2_ppm=round(_interpolate(_co2_curve(day), hour) + 9 * _ripple(minutes)),
        temperature_c=round(temperature + 0.12 * _ripple(minutes / 5), 1),
        humidity_pct=round(humidity + 0.7 * _ripple(minutes / 4), 1),
    )


def weather_observation(ts: dt.datetime, zone: ZoneInfo) -> WeatherCurrent:
    day, hour = _local(ts, zone)
    code, _ = _day_weather(day)
    wet = 22.0 if code == _RAIN else 0.0
    humidity = 60.0 + 9.0 * _season(day) + wet + 13.0 * math.cos(2 * math.pi * (hour - 5) / 24)
    return WeatherCurrent(
        ts=ts,
        source=WeatherSource.JMA,
        temperature_c=round(_outdoor_temperature(day, hour), 1),
        humidity_pct=float(round(min(humidity, 98.0))),
        weather_code=code,
        fetched_at=ts,
    )


def daily_forecast(day: dt.date, fetched_at: dt.datetime) -> WeatherDaily:
    code, _ = _day_weather(day)
    hours = [_outdoor_temperature(day, hour) for hour in range(24)]
    chances = {100: (0, 10), 101: (10, 20), 200: (30, 40), _RAIN: (70, 90)}[code]
    return WeatherDaily(
        date=day,
        source=WeatherSource.JMA,
        temp_max_c=round(max(hours)),
        temp_min_c=round(min(hours)),
        weather_code=code,
        precip_prob_max=_random(day, "rain").choice(chances),
        fetched_at=fetched_at,
    )


def condition_entry(day: dt.date) -> ConditionEntry | None:
    """その日の体調。ときどき、記録していない日がある。"""
    random = _random(day, "condition")
    if random.random() < 0.12:
        return None
    levels = (ConditionLevel.GOOD, ConditionLevel.NORMAL, ConditionLevel.BAD)
    level = random.choices(levels, (5, 4, 1))[0]
    slept = {ConditionLevel.GOOD: 7.5, ConditionLevel.NORMAL: 6.5, ConditionLevel.BAD: 5.0}[level]
    return ConditionEntry(
        date=day,
        condition=level,
        body_temp_c=round(random.uniform(36.2, 36.8) + (0.5 if level == "bad" else 0), 1),
        sleep_hours=round((slept + random.uniform(-0.8, 0.8)) * 2) / 2,
        memo=random.choice(_MEMOS) if random.random() < 0.3 else None,
    )


def times(after: dt.datetime, until: dt.datetime, step: dt.timedelta) -> Iterator[dt.datetime]:
    """after より後、until までの、step ごとの時刻（どこから始めても同じ時刻になる）。"""
    seconds = int(step.total_seconds())
    current = (int(after.timestamp()) // seconds + 1) * seconds
    last = until.timestamp()
    while current <= last:
        yield dt.datetime.fromtimestamp(current, dt.UTC)
        current += seconds


def indoor_readings(after: dt.datetime, until: dt.datetime, zone: ZoneInfo) -> list[IndoorReading]:
    return [indoor_reading(ts, zone) for ts in times(after, until, _MINUTE)]


def weather_observations(
    after: dt.datetime, until: dt.datetime, zone: ZoneInfo
) -> list[WeatherCurrent]:
    return [weather_observation(ts, zone) for ts in times(after, until, WEATHER_INTERVAL)]
