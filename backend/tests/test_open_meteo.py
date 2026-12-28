"""Open-Meteo 応答の解釈（DSN-0077）のテスト。"""

from __future__ import annotations

import datetime as dt
from typing import Any

import httpx
import pytest

from co2_monitor.integrations.open_meteo import FORECAST_URL, OpenMeteoClient, parse_forecast
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import WeatherSource

FETCHED_AT = dt.datetime(2026, 11, 3, 11, 20, tzinfo=dt.UTC)
JST = dt.timezone(dt.timedelta(hours=9))


def sample_payload() -> dict[str, Any]:
    return {
        "latitude": 35.68,
        "longitude": 139.77,
        "utc_offset_seconds": 32400,
        "timezone": "Asia/Tokyo",
        "current": {
            "time": "2026-11-03T20:15",
            "interval": 900,
            "temperature_2m": 14.2,
            "relative_humidity_2m": 63,
            "weather_code": 3,
        },
        "daily": {
            "time": ["2026-11-03"],
            "weather_code": [61],
            "temperature_2m_max": [18.4],
            "temperature_2m_min": [11.0],
            "precipitation_probability_max": [40],
        },
    }


def test_parse_forecast() -> None:
    snapshot = parse_forecast(sample_payload(), fetched_at=FETCHED_AT)

    assert snapshot.current.ts == dt.datetime(2026, 11, 3, 20, 15, tzinfo=JST)
    assert snapshot.current.source is WeatherSource.OPEN_METEO
    assert snapshot.current.temperature_c == 14.2
    assert snapshot.current.humidity_pct == 63.0
    assert snapshot.current.weather_code == 3
    assert snapshot.current.fetched_at == FETCHED_AT

    (today,) = snapshot.daily
    assert today.date == dt.date(2026, 11, 3)
    assert today.source is WeatherSource.OPEN_METEO
    assert today.temp_max_c == 18.4
    assert today.temp_min_c == 11.0
    assert today.weather_code == 61
    assert today.precip_prob_max == 40
    assert today.fetched_at == FETCHED_AT


def test_parse_forecast_accepts_null_values() -> None:
    payload = sample_payload()
    payload["daily"]["precipitation_probability_max"] = [None]
    payload["current"]["temperature_2m"] = None

    snapshot = parse_forecast(payload, fetched_at=FETCHED_AT)

    assert snapshot.daily[0].precip_prob_max is None
    assert snapshot.current.temperature_c is None


@pytest.mark.parametrize(
    "broken",
    [
        lambda p: p.pop("current"),
        lambda p: p["daily"].update(time=[]),
        lambda p: p["current"].update(time="not a time"),
        lambda p: p["current"].update(weather_code="cloudy"),
    ],
)
def test_parse_forecast_rejects_unexpected_payload(broken: Any) -> None:
    payload = sample_payload()
    broken(payload)

    with pytest.raises(WeatherFetchError):
        parse_forecast(payload, fetched_at=FETCHED_AT)


async def test_client_sends_spec_parameters() -> None:
    captured: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        captured.append(request)
        return httpx.Response(200, json=sample_payload())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = OpenMeteoClient(http, latitude=35.68, longitude=139.77, time_zone="Asia/Tokyo")
        snapshot = await client.fetch()

    assert snapshot.daily[0].date == dt.date(2026, 11, 3)
    request = captured[0]
    assert str(request.url).startswith(FORECAST_URL)
    params = request.url.params
    assert params["current"] == "temperature_2m,relative_humidity_2m,weather_code"
    assert params["daily"] == (
        "weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
    )
    assert params["timezone"] == "Asia/Tokyo"
    assert params["forecast_days"] == "1"


async def test_client_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = OpenMeteoClient(http, latitude=0, longitude=0, time_zone="Asia/Tokyo")
        with pytest.raises(httpx.HTTPStatusError):
            await client.fetch()


async def test_client_raises_fetch_error_on_invalid_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>maintenance</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        client = OpenMeteoClient(http, latitude=0, longitude=0, time_zone="Asia/Tokyo")
        with pytest.raises(WeatherFetchError):
            await client.fetch()
