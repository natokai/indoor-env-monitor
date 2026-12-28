"""座標の市区町村と、その名前を調べるテスト（DSN-0080）。

表は、地理院地図の muni.js から必要な行だけを写したもの。
"""

from __future__ import annotations

import httpx
import pytest

from co2_monitor.integrations.gsi_places import (
    MUNICIPALITY_NAMES_URL,
    REVERSE_GEOCODER_URL,
    find_municipality,
    find_municipality_name,
)
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import GeoPoint

TOKYO = GeoPoint(35.681, 139.767)
NAMES = """
GSI.MUNI_ARRAY = {};
GSI.MUNI_ARRAY["1101"] = '1,北海道,1101,札幌市　中央区';
GSI.MUNI_ARRAY["13101"] = '13,東京都,13101,千代田区';
GSI.MUNI_ARRAY["40106"] = '40,福岡県,40106,北九州市　小倉北区';
"""


async def municipality(response: httpx.Response) -> str | None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url.copy_with(query=None)) == REVERSE_GEOCODER_URL
        assert dict(request.url.params) == {"lat": "35.681", "lon": "139.767"}
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await find_municipality(http, TOKYO)


async def name_of(code: str, response: httpx.Response) -> str | None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == MUNICIPALITY_NAMES_URL
        return response

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await find_municipality_name(http, code)


@pytest.mark.parametrize(
    ("payload", "expected"),
    [
        ({"results": {"muniCd": "13101", "lv01Nm": "丸の内一丁目"}}, "13101"),
        # 先頭の 0 が落ちていても、5桁にする
        ({"results": {"muniCd": "1207", "lv01Nm": "見本"}}, "01207"),
        # 海の上と国外では、空の結果が返る
        ({}, None),
    ],
)
async def test_finds_the_municipality(payload: object, expected: str | None) -> None:
    assert await municipality(httpx.Response(200, json=payload)) == expected


@pytest.mark.parametrize("payload", [[], {"results": []}, {"results": {"muniCd": 13101}}])
async def test_rejects_an_unexpected_geocoder_response(payload: object) -> None:
    with pytest.raises(WeatherFetchError):
        await municipality(httpx.Response(200, json=payload))


async def test_raises_when_the_geocoder_fails() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        await municipality(httpx.Response(500))


@pytest.mark.parametrize(
    ("code", "expected"),
    [
        ("13101", "東京都千代田区"),
        ("40106", "福岡県北九州市小倉北区"),
        ("01101", "北海道札幌市中央区"),
        ("99999", None),
    ],
)
async def test_names_the_municipality(code: str, expected: str | None) -> None:
    assert await name_of(code, httpx.Response(200, text=NAMES)) == expected


async def test_raises_when_the_names_cannot_be_fetched() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        await name_of("13101", httpx.Response(404))
