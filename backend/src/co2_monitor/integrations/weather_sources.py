"""天気の地域を決め、選んだ取得元のクライアントを作る（DSN-0070、DSN-0080）。"""

from __future__ import annotations

import asyncio
import logging

import httpx

from co2_monitor.integrations.google_maps import read_map_link
from co2_monitor.integrations.gsi_places import find_municipality, find_municipality_name
from co2_monitor.integrations.jma import JmaClient
from co2_monitor.integrations.jma_place import find_jma_place
from co2_monitor.integrations.open_meteo import OpenMeteoClient
from co2_monitor.integrations.weather_client import (
    ObservationHistory,
    WeatherClient,
    WeatherFetchError,
)
from co2_monitor.models import (
    GeoPoint,
    MapLocation,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSource,
)

logger = logging.getLogger(__name__)


class HttpWeatherSources:
    def __init__(self, http: httpx.AsyncClient, *, time_zone: str) -> None:
        self._http = http
        self._time_zone = time_zone

    async def read_link(self, url: str) -> MapLocation:
        return await read_map_link(self._http, url)

    async def locate(self, source: WeatherSource, location: MapLocation) -> WeatherPlace:
        match source:
            case WeatherSource.JMA:
                return await self._locate_for_jma(location)
            case WeatherSource.OPEN_METEO:
                name = await self._find_name_of_point(location.point)
                return WeatherPlace(location.point, None, location.url, name or location.label)

    async def _locate_for_jma(self, location: MapLocation) -> WeatherPlace:
        municipality = await find_municipality(self._http, location.point)
        if municipality is None:
            raise WeatherPlaceError(WeatherPlaceErrorCode.OUTSIDE_JAPAN)
        jma, name = await asyncio.gather(
            find_jma_place(self._http, location.point, municipality),
            self._find_name(municipality),
        )
        return WeatherPlace(location.point, jma, location.url, name or location.label)

    async def _find_name_of_point(self, point: GeoPoint) -> str | None:
        """座標の市区町村の名前（海の上と国外は None）。"""
        try:
            municipality = await find_municipality(self._http, point)
        except (httpx.HTTPError, WeatherFetchError) as exc:
            _warn_unnamed(exc)
            return None
        return await self._find_name(municipality) if municipality else None

    async def _find_name(self, municipality: str) -> str | None:
        """市区町村の名前。表示だけに使うので、調べられなくても地域の設定は続ける。"""
        try:
            return await find_municipality_name(self._http, municipality)
        except httpx.HTTPError as exc:
            _warn_unnamed(exc)
            return None

    def connect(self, place: WeatherPlace) -> tuple[WeatherClient, ObservationHistory | None]:
        """2つ目の値は、過去の観測をさかのぼって取得するときの相手（取得できない取得元は None）。

        Open-Meteo は問い合わせ内容を変えないので（DSN-0077）、さかのぼらない。
        """
        if place.jma is not None:
            jma = JmaClient(
                self._http,
                office_code=place.jma.office_code,
                area_code=place.jma.area_code,
                forecast_temp_code=place.jma.forecast_temp_code,
                amedas_code=place.jma.amedas_code,
            )
            return jma, jma
        open_meteo = OpenMeteoClient(
            self._http,
            latitude=place.point.latitude,
            longitude=place.point.longitude,
            time_zone=self._time_zone,
        )
        return open_meteo, None


def _warn_unnamed(exc: Exception) -> None:
    # 例外の文には、座標の入った URL が含まれることがあるので、種類だけを残す（NFR-0017）
    logger.warning("Could not look up the name of the weather place: %s", type(exc).__name__)
