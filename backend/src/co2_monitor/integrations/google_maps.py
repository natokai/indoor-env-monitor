"""Google マップのリンクから場所を読み取る（DSN-0078）。

座標と名前は URL の文字から読む。Google に問い合わせるのは、短いリンク（maps.app.goo.gl）の
転送先を調べる1回だけで、転送先のページは開かない。
"""

from __future__ import annotations

import re
from typing import Final
from urllib.parse import SplitResult, parse_qs, unquote_plus, urlsplit

import httpx

from co2_monitor.models import (
    LATITUDE_RANGE,
    LONGITUDE_RANGE,
    GeoPoint,
    MapLocation,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
)

MAP_HOSTS: Final = frozenset(
    {
        "google.com",
        "www.google.com",
        "maps.google.com",
        "google.co.jp",
        "www.google.co.jp",
        "maps.google.co.jp",
    }
)
SHORT_LINK_HOST: Final = "maps.app.goo.gl"
_SHORT_LINK_PATH: Final = re.compile(r"/[A-Za-z0-9_-]+")

# 座標を丸める桁（約100m）。天気を調べるには十分で、住所までは分からない
COORDINATE_DIGITS: Final = 3

_NUMBER: Final = r"([+-]?\d{1,3}(?:\.\d+)?)"
_PAIR: Final = rf"{_NUMBER},\s*{_NUMBER}"
_PIN: Final = re.compile(rf"!3d{_NUMBER}!4d{_NUMBER}")
_PLACE_PATH: Final = re.compile(rf"/maps/(?:place|search)/{_PAIR}(?:/|$)")
_CENTER: Final = re.compile(rf"/@{_PAIR}(?:,|/|$)")
_QUERY_KEYS: Final = ("query", "q", "ll")
_LABEL_PATH: Final = re.compile(r"/maps/place/([^/@][^/]*)")
_LABEL_MAX_LENGTH: Final = 100


async def read_map_link(http: httpx.AsyncClient, url: str) -> MapLocation:
    """リンクが指す場所（座標は丸める）。

    Raises:
        httpx.HTTPError: 短いリンクの転送先を調べる通信に失敗した
        WeatherPlaceError: Google マップのリンクでない、または座標を読み取れない
    """
    pasted = url.strip()
    link = _split(pasted)
    if link is not None and _is_short_link(link):
        # 接続先は決まったホストだけにする（貼られた文字のまま問い合わせない）
        response = await http.get(f"https://{SHORT_LINK_HOST}{link.path}", follow_redirects=False)
        if response.is_server_error:
            response.raise_for_status()
        link = _split(response.headers.get("Location", ""))
        if link is None or not _is_map_link(link):
            raise WeatherPlaceError(WeatherPlaceErrorCode.NO_COORDINATES)
    if link is None or not _is_map_link(link):
        raise WeatherPlaceError(WeatherPlaceErrorCode.UNSUPPORTED_LINK)
    point = _find_point(link)
    if point is None:
        raise WeatherPlaceError(WeatherPlaceErrorCode.NO_COORDINATES)
    return MapLocation(point=point, url=pasted, label=_find_label(link))


def _split(url: str) -> SplitResult | None:
    try:
        return urlsplit(url)
    except ValueError:
        return None


def _is_short_link(link: SplitResult) -> bool:
    return (
        link.scheme == "https"
        and link.netloc == SHORT_LINK_HOST
        and _SHORT_LINK_PATH.fullmatch(link.path) is not None
    )


def _is_map_link(link: SplitResult) -> bool:
    return link.scheme in {"http", "https"} and link.netloc in MAP_HOSTS


def _find_point(link: SplitResult) -> GeoPoint | None:
    """印の位置、検索した座標、地図の中心の順に探す。"""
    path = unquote_plus(link.path)
    # 場所のページには印が複数入ることがある。最後のものが、開いている場所の位置
    if pins := _PIN.findall(path):
        return _to_point(*pins[-1])
    if match := _PLACE_PATH.search(path):
        return _to_point(*match.groups())
    query = parse_qs(link.query)
    for key in _QUERY_KEYS:
        if match := re.fullmatch(_PAIR, query.get(key, [""])[0].strip()):
            return _to_point(*match.groups())
    if match := _CENTER.search(path):
        return _to_point(*match.groups())
    return None


def _find_label(link: SplitResult) -> str | None:
    """リンクに書かれた場所の名前（座標が書かれているだけなら None）。"""
    match = _LABEL_PATH.search(link.path)
    label = unquote_plus(match.group(1)).strip() if match else ""
    if not label or "°" in label or re.fullmatch(_PAIR, label):
        return None
    return label[:_LABEL_MAX_LENGTH]


def _to_point(latitude: str, longitude: str) -> GeoPoint | None:
    point = GeoPoint(
        latitude=round(float(latitude), COORDINATE_DIGITS),
        longitude=round(float(longitude), COORDINATE_DIGITS),
    )
    if LATITUDE_RANGE.contains(point.latitude) and LONGITUDE_RANGE.contains(point.longitude):
        return point
    return None
