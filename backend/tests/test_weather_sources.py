"""リンクの場所から、天気の地域とその名前を決めるテスト（DSN-0080）。"""

from __future__ import annotations

import httpx
import pytest

from co2_monitor.integrations.gsi_places import MUNICIPALITY_NAMES_URL, REVERSE_GEOCODER_URL
from co2_monitor.integrations.weather_sources import HttpWeatherSources
from co2_monitor.models import (
    MapLocation,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSource,
)
from tests.factories import TOKYO_JMA, TOKYO_POINT
from tests.test_gsi_places import NAMES
from tests.test_jma_place import TABLES

LINK = "https://maps.app.goo.gl/AbC123"
STATION = MapLocation(TOKYO_POINT, LINK, "東京駅")
IN_CHIYODA = httpx.Response(200, json={"results": {"muniCd": "13101", "lv01Nm": "見本"}})
NAME_TABLE = httpx.Response(200, text=NAMES)
NOWHERE = httpx.Response(200, json={})
DOWN = httpx.Response(503)


async def locate(
    source: WeatherSource,
    location: MapLocation = STATION,
    *,
    geocoder: httpx.Response = IN_CHIYODA,
    names: httpx.Response = NAME_TABLE,
) -> WeatherPlace:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url.copy_with(query=None))
        if url == REVERSE_GEOCODER_URL:
            return geocoder
        if url == MUNICIPALITY_NAMES_URL:
            return names
        return httpx.Response(200, json=TABLES[url])

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        return await HttpWeatherSources(http, time_zone="Asia/Tokyo").locate(source, location)


async def test_names_the_place_for_both_sources() -> None:
    assert await locate(WeatherSource.JMA) == WeatherPlace(
        TOKYO_POINT, TOKYO_JMA, LINK, "東京都千代田区"
    )
    assert await locate(WeatherSource.OPEN_METEO) == WeatherPlace(
        TOKYO_POINT, None, LINK, "東京都千代田区"
    )


@pytest.mark.parametrize(
    ("geocoder", "names"), [(NOWHERE, NAME_TABLE), (DOWN, NAME_TABLE), (IN_CHIYODA, DOWN)]
)
async def test_uses_the_name_in_the_link_when_the_municipality_is_unknown(
    geocoder: httpx.Response, names: httpx.Response
) -> None:
    # 名前が分からなくても、天気は取得できるので断らない
    place = await locate(WeatherSource.OPEN_METEO, geocoder=geocoder, names=names)
    assert place == WeatherPlace(TOKYO_POINT, None, LINK, "東京駅")


async def test_the_name_can_stay_unknown() -> None:
    location = MapLocation(TOKYO_POINT, LINK, None)
    place = await locate(WeatherSource.OPEN_METEO, location, geocoder=NOWHERE)
    assert place.name is None


async def test_the_forecast_area_needs_the_municipality() -> None:
    with pytest.raises(WeatherPlaceError) as excinfo:
        await locate(WeatherSource.JMA, geocoder=NOWHERE)
    assert excinfo.value.code is WeatherPlaceErrorCode.OUTSIDE_JAPAN

    with pytest.raises(httpx.HTTPStatusError):
        await locate(WeatherSource.JMA, geocoder=DOWN)
