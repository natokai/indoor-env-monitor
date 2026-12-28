"""取得元の JSON の読み取りと、型の確認。

型が想定と違えば TypeError にする。取得元ごとのモジュールで WeatherFetchError に変える。
応答には地域の分かる値があるので、文には型の名前だけを書く（DSN-0119）。
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

import httpx

from co2_monitor.integrations.weather_client import WeatherFetchError


async def get_json(
    http: httpx.AsyncClient, url: str, params: Mapping[str, str | int | float] | None = None
) -> object:
    response = await http.get(url, params=params)
    response.raise_for_status()
    return decode_json(response)


def decode_json(response: httpx.Response) -> object:
    try:
        return response.json()
    except ValueError as exc:
        raise WeatherFetchError(f"invalid JSON from {response.url.host}: {exc}") from exc


def as_mapping(value: object) -> Mapping[str, object]:
    if not isinstance(value, Mapping):
        raise TypeError(f"expected an object, got {type(value).__name__}")
    return value


def as_sequence(value: object) -> Sequence[object]:
    if not isinstance(value, list):
        raise TypeError(f"expected an array, got {type(value).__name__}")
    return value


def as_str(value: object) -> str:
    if not isinstance(value, str):
        raise TypeError(f"expected a string, got {type(value).__name__}")
    return value


def as_number(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise TypeError(f"expected a number, got {type(value).__name__}")
    return float(value)
