"""外の天気（FR-0027）。"""

from __future__ import annotations

import datetime as dt
from typing import Annotated

from fastapi import APIRouter, Query

from co2_monitor.api.dependencies import (
    FromDateTimeQuery,
    SettingsDep,
    ToDateTimeQuery,
    WeatherRepositoryDep,
    ensure_valid_range,
)
from co2_monitor.api.schemas import (
    OutdoorReadingOut,
    WeatherCurrentOut,
    WeatherDailyOut,
    WeatherLatestOut,
)
from co2_monitor.models import Bucket, OutdoorReading

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/latest", response_model=WeatherLatestOut, summary="外の現在の天気と今日の予報")
async def get_latest_weather(
    repository: WeatherRepositoryDep, settings: SettingsDep
) -> WeatherLatestOut:
    today = dt.datetime.now(settings.display_zone).date()
    current = await repository.get_latest_current()
    daily = await repository.get_daily(today)
    return WeatherLatestOut(
        current=WeatherCurrentOut.model_validate(current) if current else None,
        today=WeatherDailyOut.model_validate(daily) if daily else None,
    )


@router.get("", response_model=list[OutdoorReadingOut], summary="外気温・湿度の推移")
async def list_weather(
    repository: WeatherRepositoryDep,
    settings: SettingsDep,
    start: FromDateTimeQuery,
    end: ToDateTimeQuery,
    bucket: Annotated[Bucket, Query(description="粒度（raw / 1h / 1d）")] = Bucket.RAW,
) -> list[OutdoorReading]:
    ensure_valid_range(start, end, inclusive=False)
    return await repository.list_series(start, end, bucket, settings.tz_display)
