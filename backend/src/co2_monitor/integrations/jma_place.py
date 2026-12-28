"""座標と市区町村から、気象庁の予報区域と観測の地点を決める（DSN-0081）。

市区町村のコードから、気象庁の区域の表をたどって予報区域を決める。
予報の地点までの近さだけで決めると、県境などで隣の区域を選んでしまうため。
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Collection, Mapping
from typing import Final

import httpx

from co2_monitor.integrations.json_values import (
    as_mapping,
    as_number,
    as_sequence,
    as_str,
    get_json,
)
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import GeoPoint, JmaPlace, WeatherPlaceError, WeatherPlaceErrorCode

# 府県予報区 → 一次細分区域（class10）と、予報の気温の地点
FORECAST_AREA_URL: Final = "https://www.jma.go.jp/bosai/forecast/const/forecast_area.json"
# 市区町村など（class20）→ class15 → 一次細分区域（class10）→ 府県予報区（office）
AREA_URL: Final = "https://www.jma.go.jp/bosai/common/const/area.json"
# アメダスの地点の名前・位置・観測している項目
AMEDAS_TABLE_URL: Final = "https://www.jma.go.jp/bosai/amedas/const/amedastable.json"

# 天気予報のファイルが、隣の府県予報区と一緒になっている府県予報区（十勝地方・奄美地方）
_SHARED_FORECAST_FILES: Final[Mapping[str, str]] = {"014030": "014100", "460040": "460100"}

# 観測している項目（elems）の、気温と湿度の位置
_TEMPERATURE_FLAG: Final = 0
_HUMIDITY_FLAG: Final = 6
# 山頂の地点。ふもとの気温とは大きく違うので、近くても選ばない
_SUMMIT_STATIONS: Final = frozenset({"50066"})  # 富士山

_MUNICIPALITY_DIGITS: Final = 5
_EARTH_RADIUS_KM: Final = 6371.0


async def find_jma_place(http: httpx.AsyncClient, point: GeoPoint, municipality: str) -> JmaPlace:
    """市区町村（5桁のコード）の予報区域と、座標に一番近い観測の地点。

    Raises:
        httpx.HTTPError: 通信に失敗した、またはエラー応答だった
        WeatherFetchError: 応答の形式が想定と違った
        WeatherPlaceError: 気象庁の予報区域にない市区町村だった
    """
    forecast_areas, areas, stations = await asyncio.gather(
        get_json(http, FORECAST_AREA_URL),
        get_json(http, AREA_URL),
        get_json(http, AMEDAS_TABLE_URL),
    )
    try:
        return _choose_place(
            point,
            municipality,
            forecast_areas=as_mapping(forecast_areas),
            areas=as_mapping(areas),
            stations=as_mapping(stations),
        )
    except (KeyError, IndexError, TypeError, ValueError) as exc:
        raise WeatherFetchError(f"unexpected area data: {type(exc).__name__}") from exc


def _choose_place(
    point: GeoPoint,
    municipality: str,
    *,
    forecast_areas: Mapping[str, object],
    areas: Mapping[str, object],
    stations: Mapping[str, object],
) -> JmaPlace:
    area_codes = _find_area_codes(municipality, areas)
    if not area_codes:
        raise WeatherPlaceError(WeatherPlaceErrorCode.OUTSIDE_JAPAN)

    def distance_km(station_code: str) -> float:
        # 予報の気温の地点には、アメダスの表にないものがある。位置が分からないので最後に回す
        if station_code not in stations:
            return math.inf
        return _distance_km(point, _position(as_mapping(stations[station_code])))

    # 途中で予報区域が分かれる市町村（仙台市・大津市など）では、予報の気温の地点が近いほうにする
    candidates = [
        (office_code, area_code, as_str(temp_code))
        for office_code, entries in forecast_areas.items()
        for entry in map(as_mapping, as_sequence(entries))
        if (area_code := as_str(entry["class10"])) in area_codes
        for temp_code in as_sequence(entry["amedas"])
    ]
    office_code, area_code, forecast_temp_code = min(candidates, key=lambda c: distance_km(c[2]))
    amedas_code = min(
        (code for code, station in stations.items() if _is_usable(code, as_mapping(station))),
        key=distance_km,
    )
    office_name = _name_of(as_mapping(areas["offices"])[office_code], "name")
    area_name = _name_of(as_mapping(areas["class10s"])[area_code], "name")
    return JmaPlace(
        office_code=_SHARED_FORECAST_FILES.get(office_code, office_code),
        area_code=area_code,
        forecast_temp_code=forecast_temp_code,
        amedas_code=amedas_code,
        area_name=office_name if office_name == area_name else f"{office_name} {area_name}",
        station_name=_name_of(stations[amedas_code], "kjName"),
    )


def _find_area_codes(municipality: str, areas: Mapping[str, object]) -> Collection[str]:
    """市区町村がある一次細分区域のコード。1つの市町村が複数の区域に分かれることもある。"""
    municipalities = as_mapping(areas["class20s"])
    prefix = _find_prefix(municipality, municipalities)
    return {
        _parent_of(as_mapping(areas["class15s"])[_parent_of(entry)])
        for code, entry in municipalities.items()
        if code[:_MUNICIPALITY_DIGITS] == prefix
    }


def _find_prefix(municipality: str, codes: Collection[str]) -> str | None:
    """気象庁の表での市区町村のコード（先頭5桁）。

    政令指定都市の区は表にないので、市のコードにする。区のコードは市のコードの続きの番号で、
    次の政令指定都市のコードより小さい（例：北九州市 40100、小倉北区 40106、福岡市 40130）。
    """
    prefixes = {code[:_MUNICIPALITY_DIGITS] for code in codes}
    if municipality in prefixes:
        return municipality
    prefecture_and_kind = municipality[:3]
    if prefecture_and_kind[2] != "1":
        return None
    return max(
        (p for p in prefixes if p.startswith(prefecture_and_kind) and p < municipality),
        default=None,
    )


def _parent_of(area: object) -> str:
    return as_str(as_mapping(area)["parent"])


def _name_of(entry: object, key: str) -> str:
    return as_str(as_mapping(entry)[key])


def _is_usable(code: str, station: Mapping[str, object]) -> bool:
    """気温と湿度の両方を観測している、ふもとの地点か。"""
    elements = as_str(station["elems"])
    return (
        code not in _SUMMIT_STATIONS
        and elements[_TEMPERATURE_FLAG] == "1"
        and elements[_HUMIDITY_FLAG] == "1"
    )


def _position(station: Mapping[str, object]) -> GeoPoint:
    """地点の位置。表には [度, 分] で入っている。"""
    latitude, longitude = (
        as_number(degrees) + as_number(minutes) / 60
        for degrees, minutes in (as_sequence(station["lat"]), as_sequence(station["lon"]))
    )
    return GeoPoint(latitude=latitude, longitude=longitude)


def _distance_km(a: GeoPoint, b: GeoPoint) -> float:
    """2点の間の距離（球面上）。"""
    lat_a, lat_b = math.radians(a.latitude), math.radians(b.latitude)
    half_lat = (lat_b - lat_a) / 2
    half_lon = math.radians(b.longitude - a.longitude) / 2
    h = math.sin(half_lat) ** 2 + math.cos(lat_a) * math.cos(lat_b) * math.sin(half_lon) ** 2
    return 2 * _EARTH_RADIUS_KM * math.asin(math.sqrt(h))
