"""座標から、気象庁の予報区域と観測の地点を決めるテスト（DSN-0081）。

表は、気象庁の forecast_area.json・area.json・amedastable.json から必要な行だけを写したもの。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any, Final

import httpx
import pytest

from co2_monitor.integrations.jma_place import (
    AMEDAS_TABLE_URL,
    AREA_URL,
    FORECAST_AREA_URL,
    find_jma_place,
)
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import GeoPoint, JmaPlace, WeatherPlaceError, WeatherPlaceErrorCode

TEMP_AND_HUMIDITY: Final = "11112010"


def station(name: str, lat: tuple[int, float], lon: tuple[int, float], elems: str) -> Any:
    return {"type": "C", "elems": elems, "lat": list(lat), "lon": list(lon), "kjName": name}


TABLES: Final[Mapping[str, Any]] = {
    FORECAST_AREA_URL: {
        "130000": [
            {"class10": "130010", "amedas": ["44132"], "class20": "1310100"},
            {"class10": "130020", "amedas": ["44172"], "class20": "1336100"},
        ],
        "040000": [
            {"class10": "040010", "amedas": ["34392"], "class20": "0410001"},
            {"class10": "040020", "amedas": ["34461"], "class20": "0420600"},
        ],
        "014030": [{"class10": "014030", "amedas": ["20432"], "class20": "0120700"}],
        "400000": [
            {"class10": "400010", "amedas": ["82182"], "class20": "4013000"},
            {"class10": "400020", "amedas": ["82056"], "class20": "4010000"},
        ],
        # 予報の気温の地点の1つ（99999）は、アメダスの表にない
        "460100": [
            {"class10": "460010", "amedas": ["99999", "88317", "88061"], "class20": "4620100"}
        ],
    },
    AREA_URL: {
        "offices": {
            "130000": {"name": "東京都"},
            "040000": {"name": "宮城県"},
            "014030": {"name": "十勝地方"},
            "400000": {"name": "福岡県"},
            "460100": {"name": "鹿児島県（奄美地方除く）"},
        },
        "class10s": {
            "130010": {"name": "東京地方", "parent": "130000"},
            "130020": {"name": "伊豆諸島北部", "parent": "130000"},
            "040010": {"name": "東部", "parent": "040000"},
            "040020": {"name": "西部", "parent": "040000"},
            "014030": {"name": "十勝地方", "parent": "014030"},
            "400010": {"name": "福岡地方", "parent": "400000"},
            "400020": {"name": "北九州地方", "parent": "400000"},
            "460010": {"name": "薩摩地方", "parent": "460100"},
        },
        "class15s": {
            "130011": {"parent": "130010"},
            "040011": {"parent": "040010"},
            "040021": {"parent": "040020"},
            "014031": {"parent": "014030"},
            "400011": {"parent": "400010"},
            "400021": {"parent": "400020"},
            "460011": {"parent": "460010"},
        },
        "class20s": {
            "1310100": {"parent": "130011"},
            "0410001": {"parent": "040011"},
            "0410002": {"parent": "040021"},
            "0120700": {"parent": "014031"},
            "4010000": {"parent": "400021"},
            "4013000": {"parent": "400011"},
            "4620100": {"parent": "460011"},
        },
    },
    AMEDAS_TABLE_URL: {
        "44132": station("東京", (35, 41.5), (139, 45.0), "11111111"),
        "44172": station("大島", (34, 44.9), (139, 21.7), "11111111"),
        "34392": station("仙台", (38, 15.7), (140, 53.8), "11111111"),
        "34461": station("白石", (38, 0.2), (140, 36.6), TEMP_AND_HUMIDITY),
        "20432": station("帯広", (42, 55.3), (143, 12.7), "11111111"),
        "82056": station("八幡", (33, 51.1), (130, 44.6), TEMP_AND_HUMIDITY),
        "82182": station("福岡", (33, 34.9), (130, 22.5), "11111111"),
        "88317": station("鹿児島", (31, 33.3), (130, 32.8), "11111111"),
        "88061": station("阿久根", (32, 1.6), (130, 12.0), "11111111"),
        # 丸の内の隣にある、降水だけ・気温だけの地点と、山頂の地点（作った値）
        "90001": station("降水だけ", (35, 40.9), (139, 46.0), "01000000"),
        "90002": station("湿度なし", (35, 40.9), (139, 46.0), "11110000"),
        "50066": station("富士山", (35, 40.9), (139, 46.0), "10001011"),
    },
}


async def find(
    latitude: float, longitude: float, municipality: str, table: httpx.Response | None = None
) -> JmaPlace:
    def handler(request: httpx.Request) -> httpx.Response:
        return table or httpx.Response(200, json=TABLES[str(request.url)])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await find_jma_place(http, GeoPoint(latitude, longitude), municipality)


@pytest.mark.parametrize(
    ("latitude", "longitude", "code", "expected"),
    [
        # 観測の地点は、気温と湿度の両方を観測している、山頂でない一番近い地点
        (
            35.681,
            139.767,
            "13101",
            JmaPlace("130000", "130010", "44132", "44132", "東京都 東京地方", "東京"),
        ),
        # 政令指定都市の区は、市のコードで探す（小倉北区 40106 → 北九州市 40100）
        (
            33.884,
            130.875,
            "40106",
            JmaPlace("400000", "400020", "82056", "82056", "福岡県 北九州地方", "八幡"),
        ),
        # 中央区 40133 → 福岡市 40130（番号がもっと小さい北九州市にはしない）
        (
            33.59,
            130.401,
            "40133",
            JmaPlace("400000", "400010", "82182", "82182", "福岡県 福岡地方", "福岡"),
        ),
        # 途中で予報区域が分かれる市は、予報の気温の地点が近いほう
        (
            38.268,
            140.869,
            "04101",
            JmaPlace("040000", "040010", "34392", "34392", "宮城県 東部", "仙台"),
        ),
        (
            38.05,
            140.65,
            "04104",
            JmaPlace("040000", "040020", "34461", "34461", "宮城県 西部", "白石"),
        ),
        # 十勝地方の予報は、釧路・根室地方のファイルに入っている
        (
            42.924,
            143.196,
            "01207",
            JmaPlace("014100", "014030", "20432", "20432", "十勝地方", "帯広"),
        ),
        # 予報の気温の地点が複数ある区域は、一番近い地点
        (
            32.02,
            130.2,
            "46201",
            JmaPlace(
                "460100", "460010", "88061", "88061", "鹿児島県（奄美地方除く） 薩摩地方", "阿久根"
            ),
        ),
    ],
)
async def test_finds_the_forecast_area_and_the_station(
    latitude: float, longitude: float, code: str, expected: JmaPlace
) -> None:
    assert await find(latitude, longitude, code) == expected


async def test_reports_a_municipality_outside_the_forecast_areas() -> None:
    with pytest.raises(WeatherPlaceError) as excinfo:
        await find(37.56, 126.98, "99999")
    assert excinfo.value.code is WeatherPlaceErrorCode.OUTSIDE_JAPAN


async def test_rejects_an_unexpected_table() -> None:
    with pytest.raises(WeatherFetchError) as excinfo:
        await find(35.681, 139.767, "13101", table=httpx.Response(200, json={"a": 1}))
    # KeyError の文には、地域のコードが入ることがある
    assert str(excinfo.value) == "unexpected area data: KeyError"


async def test_raises_on_an_http_error() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        await find(35.681, 139.767, "13101", table=httpx.Response(500))
