"""座標の市区町村と、その名前を国土地理院のデータで調べる（DSN-0080）。"""

from __future__ import annotations

import re
from typing import Final

import httpx

from co2_monitor.integrations.json_values import as_mapping, as_str, get_json
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import GeoPoint

REVERSE_GEOCODER_URL: Final = "https://mreversegeocoder.gsi.go.jp/reverse-geocoder/LonLatToAddress"
# 市区町村のコードと名前の表（地理院地図の JavaScript。逆ジオコーダはコードだけを返す）
MUNICIPALITY_NAMES_URL: Final = "https://maps.gsi.go.jp/js/muni.js"

_MUNICIPALITY_DIGITS: Final = 5
# 例：GSI.MUNI_ARRAY["40106"] = '40,福岡県,40106,北九州市　小倉北区';
_NAME_ENTRY: Final = r"""MUNI_ARRAY\["{code}"\]\s*=\s*'\d+,([^,']+),\d+,([^,']+)'"""


async def find_municipality(http: httpx.AsyncClient, point: GeoPoint) -> str | None:
    """市区町村のコード（5桁）。海の上と国外は None。

    Raises:
        httpx.HTTPError: 通信に失敗した、またはエラー応答だった
        WeatherFetchError: 応答の形式が想定と違った
    """
    location = await get_json(
        http, REVERSE_GEOCODER_URL, {"lat": point.latitude, "lon": point.longitude}
    )
    try:
        results = as_mapping(location).get("results")
        if results is None:
            return None
        return as_str(as_mapping(results)["muniCd"]).zfill(_MUNICIPALITY_DIGITS)
    except (KeyError, TypeError) as exc:
        raise WeatherFetchError(f"unexpected municipality data: {exc!r}") from exc


async def find_municipality_name(http: httpx.AsyncClient, code: str) -> str | None:
    """都道府県と市区町村の名前（例：福岡県北九州市小倉北区）。表になければ None。

    Raises:
        httpx.HTTPError: 通信に失敗した、またはエラー応答だった
    """
    response = await http.get(MUNICIPALITY_NAMES_URL)
    response.raise_for_status()
    # 表のコードには、先頭の 0 がない
    match = re.search(_NAME_ENTRY.format(code=int(code)), response.text)
    if match is None:
        return None
    prefecture, municipality = match.groups()
    # 政令指定都市の市と区の間に、全角の空白が入っている
    return prefecture + municipality.replace("\u3000", "")
