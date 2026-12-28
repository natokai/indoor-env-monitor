"""天気の取得元（DSN-0070）に共通の決まり。取得元ごとのクライアントはこの形に合わせる。"""

from __future__ import annotations

import datetime as dt
from typing import Protocol

import httpx

from co2_monitor.models import OutdoorReading, WeatherSnapshot, WeatherSource


class WeatherFetchError(RuntimeError):
    """取得元の応答を解釈できなかった。文には、地域の分かる値を含めない（DSN-0119）。"""


def describe_error(exc: Exception) -> str:
    """ログに書く失敗の内容。通信の失敗は、URL を含まない種類と番号だけにする（DSN-0119）。"""
    if isinstance(exc, httpx.HTTPStatusError):
        return f"{type(exc).__name__} (HTTP {exc.response.status_code})"
    if isinstance(exc, httpx.HTTPError):
        return type(exc).__name__
    return str(exc)


class WeatherClient(Protocol):
    async def fetch(self) -> WeatherSnapshot:
        """現在の天気と、今日からの予報を取得する。

        Raises:
            httpx.HTTPError: 通信に失敗した、またはエラー応答だった
            WeatherFetchError: 応答の形式が想定と違った
        """
        ...


class ObservationHistory(Protocol):
    """過去の観測をさかのぼって取得できる取得元（FR-0030：止まっていた間の抜けを埋める）。"""

    @property
    def source(self) -> WeatherSource:
        """保存する行の取得元。"""
        ...

    @property
    def observation_interval(self) -> dt.timedelta:
        """観測の間隔。保存した観測の間がこれより開いていたら抜けとみなす。"""
        ...

    async def fetch_observations(
        self, after: dt.datetime, before: dt.datetime
    ) -> list[OutdoorReading]:
        """after より後、before より前の観測（時刻順）。取得元に残っていない分は含めない。

        Raises:
            httpx.HTTPError: 通信に失敗した、またはサーバーのエラー応答だった
            WeatherFetchError: 応答の形式が想定と違った
        """
        ...
