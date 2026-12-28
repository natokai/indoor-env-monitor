"""Google マップのリンクから場所を読み取るテスト（DSN-0078）。"""

from __future__ import annotations

import httpx
import pytest

from co2_monitor.integrations.google_maps import read_map_link
from co2_monitor.models import GeoPoint, MapLocation, WeatherPlaceError, WeatherPlaceErrorCode

TOKYO = GeoPoint(latitude=35.681, longitude=139.767)


async def read(url: str, *responses: httpx.Response) -> tuple[MapLocation, list[str]]:
    """リンクを読む。問い合わせた URL も返す。"""
    requested: list[str] = []
    remaining = list(responses)

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return remaining.pop(0)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await read_map_link(http, url), requested


@pytest.mark.parametrize(
    "url",
    [
        # 地図の中心
        "https://www.google.com/maps/@35.6812,139.7671,15z",
        "https://www.google.co.jp/maps/@35.6812,139.7671,15z?hl=ja&entry=ttu",
        # 場所：印の位置（!3d・!4d）を、地図の中心（@）より優先する
        "https://www.google.com/maps/place/%E6%9D%B1%E4%BA%AC%E9%A7%85/@35.70,139.90,17z/"
        "data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d35.6812!4d139.7671!16zL20v",
        # 座標での検索
        "https://www.google.com/maps/search/35.6812,+139.7671",
        "https://www.google.com/maps/place/35.6812,139.7671",
        "https://www.google.com/maps/search/?api=1&query=35.6812%2C139.7671",
        "https://maps.google.com/?q=35.6812,139.7671",
        "https://maps.google.com/maps?ll=35.6812,139.7671&z=15",
        "  https://www.google.com/maps/@35.6812,139.7671,15z\n",
    ],
)
async def test_reads_the_coordinates_without_any_request(url: str) -> None:
    # 小数3桁（約100m）に丸める。住所が分かるほど細かい位置は持たない
    location, requested = await read(url)
    assert (location.point, requested) == (TOKYO, [])
    # リンクは、前後の空白のほかは貼ったまま持つ
    assert location.url == url.strip()


async def test_reads_negative_coordinates() -> None:
    location, _ = await read("https://www.google.com/maps/@-33.8568,-70.5,15z")
    assert location.point == GeoPoint(latitude=-33.857, longitude=-70.5)


@pytest.mark.parametrize(
    ("path", "label"),
    [
        ("place/%E6%9D%B1%E4%BA%AC%E9%A7%85/@35.6812,139.7671,17z", "東京駅"),
        ("place/Sydney+Opera+House/@-33.8568,151.2153,17z", "Sydney Opera House"),
        ("place/" + "x" * 300 + "/@35.6812,139.7671,17z", "x" * 100),
        # 座標は、場所の名前として扱わない
        ("place/35.6812,139.7671/@35.6812,139.7671,17z", None),
        ("place/35%C2%B040'52.3%22N+139%C2%B046'01.6%22E/@35.6812,139.7671,17z", None),
        ("place/+/@35.6812,139.7671,17z", None),
        ("@35.6812,139.7671,15z", None),
        ("search/35.6812,+139.7671", None),
    ],
)
async def test_reads_the_name_written_in_the_link(path: str, label: str | None) -> None:
    location, _ = await read(f"https://www.google.com/maps/{path}")
    assert location.label == label


async def test_follows_a_short_link_only_once() -> None:
    target = "https://www.google.com/maps/place/%E6%9D%B1%E4%BA%AC%E9%A7%85/@35.6812,139.7671,15z"
    location, requested = await read(
        "https://maps.app.goo.gl/AbC123?g_st=ic",
        httpx.Response(302, headers={"Location": target}),
    )
    # 転送先ではなく、貼ったリンクを持つ
    assert location == MapLocation(TOKYO, "https://maps.app.goo.gl/AbC123?g_st=ic", "東京駅")
    # 転送先の Google マップは開かない
    assert requested == ["https://maps.app.goo.gl/AbC123"]


async def fail(url: str, *responses: httpx.Response) -> WeatherPlaceErrorCode:
    with pytest.raises(WeatherPlaceError) as excinfo:
        await read(url, *responses)
    return excinfo.value.code


@pytest.mark.parametrize(
    "url",
    [
        "",
        "東京駅",
        "35.6812,139.7671",
        "http://127.0.0.1:8000/maps/@35.6812,139.7671,15z",
        "https://evil.example/maps/@35.6812,139.7671,15z",
        "https://www.google.com.evil.example/maps/@35.6812,139.7671,15z",
        "https://www.google.com@evil.example/maps/@35.6812,139.7671,15z",
        "file:///maps/@35.6812,139.7671,15z",
        "https://[broken/maps/@35.6812,139.7671,15z",
        # 短いリンクの形でないもの
        "http://maps.app.goo.gl/AbC123",
        "https://maps.app.goo.gl:8443/AbC123",
        "https://user@maps.app.goo.gl/AbC123",
        "https://maps.app.goo.gl/",
        "https://maps.app.goo.gl/a/../b",
    ],
)
async def test_rejects_other_links_without_any_request(url: str) -> None:
    # 偽物の接続先は応答を用意していないので、問い合わせたら別の例外で失敗する
    assert await fail(url) is WeatherPlaceErrorCode.UNSUPPORTED_LINK


@pytest.mark.parametrize(
    "url",
    [
        "https://www.google.com/maps",
        "https://www.google.com/maps/place/%E6%9D%B1%E4%BA%AC%E9%A7%85",
        "https://www.google.com/maps/@95.0,139.7671,15z",
        "https://www.google.com/maps/@35.0,190.5,15z",
        "https://maps.google.com/?q=%E6%9D%B1%E4%BA%AC%E9%A7%85",
    ],
)
async def test_reports_a_link_without_usable_coordinates(url: str) -> None:
    assert await fail(url) is WeatherPlaceErrorCode.NO_COORDINATES


@pytest.mark.parametrize(
    "response",
    [
        httpx.Response(404),
        httpx.Response(302, headers={"Location": "https://maps.google.com/?q=Tokyo"}),
        httpx.Response(302, headers={"Location": "https://evil.example/@35.6812,139.7671,15z"}),
        httpx.Response(302, headers={"Location": "https://maps.app.goo.gl/Another"}),
    ],
)
async def test_reports_a_short_link_that_leads_to_no_coordinates(response: httpx.Response) -> None:
    code = await fail("https://maps.app.goo.gl/AbC123", response)
    assert code is WeatherPlaceErrorCode.NO_COORDINATES


async def test_a_server_error_is_not_reported_as_a_bad_link() -> None:
    with pytest.raises(httpx.HTTPStatusError):
        await read("https://maps.app.goo.gl/AbC123", httpx.Response(503))
