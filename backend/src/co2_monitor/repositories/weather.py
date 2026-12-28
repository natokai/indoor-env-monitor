"""weather_current（現在の天気）・weather_daily（日ごとの予報）・weather_place（地域）の読み書き。"""

from __future__ import annotations

import datetime as dt
from collections.abc import Sequence
from dataclasses import asdict
from itertools import pairwise
from typing import Any, Final
from zoneinfo import ZoneInfo

from sqlalchemy import Row, case, delete, func, select
from sqlalchemy.dialects.sqlite import Insert, insert
from sqlalchemy.ext.asyncio import AsyncConnection

from co2_monitor.database import Database
from co2_monitor.models import (
    Bucket,
    GeoPoint,
    JmaPlace,
    OutdoorReading,
    WeatherCurrent,
    WeatherDaily,
    WeatherPlace,
    WeatherSnapshot,
    WeatherSource,
)
from co2_monitor.repositories.time_buckets import average_by_bucket, round_half_up
from co2_monitor.schema import weather_current, weather_daily, weather_place

_PLACE_ID: Final = 1


def _upsert_current(current: WeatherCurrent) -> Insert:
    """同じ観測時刻を再取得したときは、新しい内容で上書きする。"""
    row = {
        "ts": current.ts,
        "source": current.source.value,
        "temperature_c": current.temperature_c,
        "humidity_pct": current.humidity_pct,
        "weather_code": current.weather_code,
        "fetched_at": current.fetched_at,
    }
    return (
        insert(weather_current)
        .values(row)
        .on_conflict_do_update(index_elements=[weather_current.c.ts], set_=row)
    )


def _upsert_daily(daily: WeatherDaily) -> Insert:
    """同じ日付を再取得したときは、新しい予報で上書きする。

    同じ取得元なら、新しい予報にない値（NULL）は前に保存した値を残す。
    取得元が変わったら（天気コードの種類が変わるので）新しい内容だけにする。
    """
    values = {
        "temp_max_c": daily.temp_max_c,
        "temp_min_c": daily.temp_min_c,
        "weather_code": daily.weather_code,
        "precip_prob_max": daily.precip_prob_max,
    }
    origin = {"source": daily.source.value, "fetched_at": daily.fetched_at}
    statement = insert(weather_daily).values(date=daily.date, **values, **origin)
    old, new = weather_daily.c, statement.excluded
    merged = {
        name: case(
            (old.source == new.source, func.coalesce(new[name], old[name])),
            else_=new[name],
        )
        for name in values
    }
    return statement.on_conflict_do_update(index_elements=[old.date], set_=merged | origin)


def _to_current(row: Row[Any]) -> WeatherCurrent:
    return WeatherCurrent(
        ts=row.ts,
        source=WeatherSource(row.source),
        temperature_c=row.temperature_c,
        humidity_pct=row.humidity_pct,
        weather_code=row.weather_code,
        fetched_at=row.fetched_at,
    )


def _to_daily(row: Row[Any]) -> WeatherDaily:
    return WeatherDaily(
        date=row.date,
        source=WeatherSource(row.source),
        temp_max_c=row.temp_max_c,
        temp_min_c=row.temp_min_c,
        weather_code=row.weather_code,
        precip_prob_max=row.precip_prob_max,
        fetched_at=row.fetched_at,
    )


async def _save_snapshot(conn: AsyncConnection, snapshot: WeatherSnapshot) -> None:
    await conn.execute(_upsert_current(snapshot.current))
    for daily in snapshot.daily:
        await conn.execute(_upsert_daily(daily))


class WeatherRepository:
    def __init__(self, database: Database) -> None:
        self._database = database

    async def save_snapshot(self, snapshot: WeatherSnapshot) -> None:
        async with self._database.write() as conn:
            await _save_snapshot(conn, snapshot)

    async def get_place(self) -> WeatherPlace | None:
        async with self._database.read() as conn:
            row = (await conn.execute(select(weather_place))).one_or_none()
        if row is None:
            return None
        return WeatherPlace(
            point=GeoPoint(latitude=row.latitude, longitude=row.longitude),
            jma=None if row.jma is None else JmaPlace(**row.jma),
            map_url=row.map_url,
            name=row.name,
        )

    async def replace_place(
        self, place: WeatherPlace, snapshot: WeatherSnapshot, today: dt.date
    ) -> None:
        """地域の設定と、その地域の最初の天気を保存する（FR-0034）。

        前の地域の、今日からの予報と、新しい地域の観測より新しい観測（最新の値として出て
        しまうもの）は消す。それまでの観測は残す。
        """
        row = {
            "latitude": place.point.latitude,
            "longitude": place.point.longitude,
            "jma": None if place.jma is None else asdict(place.jma),
            "map_url": place.map_url,
            "name": place.name,
        }
        async with self._database.write() as conn:
            await conn.execute(
                insert(weather_place)
                .values(id=_PLACE_ID, **row)
                .on_conflict_do_update(index_elements=[weather_place.c.id], set_=row)
            )
            await conn.execute(delete(weather_daily).where(weather_daily.c.date >= today))
            await conn.execute(
                delete(weather_current).where(weather_current.c.ts > snapshot.current.ts)
            )
            await _save_snapshot(conn, snapshot)

    async def add_observations(
        self,
        source: WeatherSource,
        readings: Sequence[OutdoorReading],
        fetched_at: dt.datetime,
    ) -> int:
        """さかのぼって取得した観測を保存する（FR-0030）。すでにある時刻は変えない。保存した行数を返す。

        その時刻に出ていた予報は分からないので、天気コードは空にする。
        """
        added = 0
        async with self._database.write() as conn:
            for reading in readings:
                statement = insert(weather_current).values(
                    ts=reading.ts,
                    source=source.value,
                    temperature_c=reading.temperature_c,
                    humidity_pct=reading.humidity_pct,
                    fetched_at=fetched_at,
                )
                added += (await conn.execute(statement.on_conflict_do_nothing())).rowcount
        return added

    async def list_observation_gaps(
        self, start: dt.datetime, end: dt.datetime, interval: dt.timedelta
    ) -> list[tuple[dt.datetime, dt.datetime]]:
        """期間 (start, end] の観測の抜け（前後の観測の時刻の組。start は観測がある扱い）。

        間が interval より開いた所を抜けとする。取得元は問わない。
        end の観測は保存してあること（そこまでの抜けを返すため）。
        """
        ts = weather_current.c.ts
        query = select(ts).where(ts > start, ts <= end).order_by(ts)
        async with self._database.read() as conn:
            observed = await conn.scalars(query)
        return [
            (previous, following)
            for previous, following in pairwise([start, *observed])
            if following - previous > interval
        ]

    async def get_latest_current(self) -> WeatherCurrent | None:
        query = select(weather_current).order_by(weather_current.c.ts.desc()).limit(1)
        async with self._database.read() as conn:
            row = (await conn.execute(query)).one_or_none()
        return _to_current(row) if row else None

    async def get_daily(self, date: dt.date) -> WeatherDaily | None:
        query = select(weather_daily).where(weather_daily.c.date == date)
        async with self._database.read() as conn:
            row = (await conn.execute(query)).one_or_none()
        return _to_daily(row) if row else None

    async def list_series(
        self, start: dt.datetime, end: dt.datetime, bucket: Bucket, time_zone: str
    ) -> list[OutdoorReading]:
        """期間 [start, end) の外気温・湿度の推移。bucket が raw 以外なら平均を返す。"""
        columns = weather_current.c
        if bucket is Bucket.RAW:
            query = (
                select(columns.ts, columns.temperature_c, columns.humidity_pct)
                .where(columns.ts >= start, columns.ts < end)
                .order_by(columns.ts)
            )
            async with self._database.read() as conn:
                return [OutdoorReading(*row) for row in await conn.execute(query)]

        async with self._database.read() as conn:
            averages = await average_by_bucket(
                conn,
                weather_current,
                {"temperature_c": columns.temperature_c, "humidity_pct": columns.humidity_pct},
                start,
                end,
                bucket,
                ZoneInfo(time_zone),
            )
        return [
            OutdoorReading(
                ts=ts,
                temperature_c=round_half_up(row.temperature_c, 1),
                humidity_pct=round_half_up(row.humidity_pct, 1),
            )
            for ts, row in averages
        ]
