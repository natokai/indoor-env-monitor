"""Open-Meteo Forecast API（DSN-0077）。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Mapping
from typing import Any, Final

import httpx

from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import WeatherCurrent, WeatherDaily, WeatherSnapshot, WeatherSource

FORECAST_URL: Final = "https://api.open-meteo.com/v1/forecast"
CURRENT_VARIABLES: Final = ("temperature_2m", "relative_humidity_2m", "weather_code")
DAILY_VARIABLES: Final = (
    "weather_code",
    "temperature_2m_max",
    "temperature_2m_min",
    "precipitation_probability_max",
)


class OpenMeteoClient:
    def __init__(
        self,
        http: httpx.AsyncClient,
        *,
        latitude: float,
        longitude: float,
        time_zone: str,
    ) -> None:
        self._http = http
        self._params: dict[str, str | int | float] = {
            "latitude": latitude,
            "longitude": longitude,
            "current": ",".join(CURRENT_VARIABLES),
            "daily": ",".join(DAILY_VARIABLES),
            "timezone": time_zone,
            "forecast_days": 1,
        }

    async def fetch(self) -> WeatherSnapshot:
        """現在の天気と今日の予報を取得する。

        Raises:
            httpx.HTTPError: 通信に失敗した、またはエラー応答だった
            WeatherFetchError: 応答の形式が想定と違った
        """
        response = await self._http.get(FORECAST_URL, params=self._params)
        response.raise_for_status()
        try:
            payload = response.json()
        except ValueError as exc:
            raise WeatherFetchError(f"Open-Meteo returned invalid JSON: {exc}") from exc
        return parse_forecast(payload, fetched_at=dt.datetime.now(dt.UTC))


def parse_forecast(payload: Mapping[str, Any], *, fetched_at: dt.datetime) -> WeatherSnapshot:
    """Open-Meteo の応答を解釈する。

    時刻は `timezone` で指定した地方時（オフセットなし）で返るので、
    `utc_offset_seconds` を付けてタイムゾーン付きにする。
    """
    try:
        zone = dt.timezone(dt.timedelta(seconds=int(payload["utc_offset_seconds"])))
        current = payload["current"]
        daily = payload["daily"]

        weather_current = WeatherCurrent(
            ts=dt.datetime.fromisoformat(current["time"]).replace(tzinfo=zone),
            source=WeatherSource.OPEN_METEO,
            temperature_c=_optional_float(current.get("temperature_2m")),
            humidity_pct=_optional_float(current.get("relative_humidity_2m")),
            weather_code=_optional_int(current.get("weather_code")),
            fetched_at=fetched_at,
        )
        weather_today = WeatherDaily(
            date=dt.date.fromisoformat(daily["time"][0]),
            source=WeatherSource.OPEN_METEO,
            temp_max_c=_optional_float(daily["temperature_2m_max"][0]),
            temp_min_c=_optional_float(daily["temperature_2m_min"][0]),
            weather_code=_optional_int(daily["weather_code"][0]),
            precip_prob_max=_optional_int(daily["precipitation_probability_max"][0]),
            fetched_at=fetched_at,
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherFetchError(f"unexpected Open-Meteo response: {exc!r}") from exc

    return WeatherSnapshot(current=weather_current, daily=(weather_today,))


def _optional_float(value: object) -> float | None:
    if value is None:
        return None
    if not isinstance(value, int | float):
        raise TypeError(f"expected a number, got {value!r}")
    return float(value)


def _optional_int(value: object) -> int | None:
    number = _optional_float(value)
    return round(number) if number is not None else None
