"""室内の値（FR-0051）と、推移の数値・外との差（FR-0052、FR-0054）。"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query

from co2_monitor.api.dependencies import (
    HTTP_422_UNPROCESSABLE,
    FromDateTimeQuery,
    IndoorRepositoryDep,
    SettingsDep,
    ToDateTimeQuery,
    WeatherRepositoryDep,
    ensure_valid_range,
)
from co2_monitor.api.schemas import IndoorReadingOut, IndoorSummaryOut, OutdoorDifferenceOut
from co2_monitor.config import RECORD_INTERVAL_MIN
from co2_monitor.models import Bucket, IndoorReading, IndoorSummary, OutdoorDifference
from co2_monitor.services.indoor_summary import summarize_indoor
from co2_monitor.services.outdoor_difference import compare_with_outdoor

router = APIRouter(prefix="/indoor", tags=["indoor"])


@router.get("/latest", response_model=IndoorReadingOut | None, summary="室内の最新値")
async def get_latest_indoor_reading(repository: IndoorRepositoryDep) -> IndoorReading | None:
    return await repository.get_latest()


@router.get(
    "/latest/measured",
    response_model=IndoorReadingOut | None,
    summary="端末が測ったままの最新値（補正する前）",
)
async def get_latest_measured_reading(repository: IndoorRepositoryDep) -> IndoorReading | None:
    return await repository.get_latest_measured()


@router.get("", response_model=list[IndoorReadingOut], summary="室内値の推移")
async def list_indoor_readings(
    repository: IndoorRepositoryDep,
    start: FromDateTimeQuery,
    end: ToDateTimeQuery,
    bucket: Annotated[
        Bucket,
        Query(description="粒度（raw / 1h / 1d。1d は from・to を含む日を日単位で返す）"),
    ] = Bucket.RAW,
) -> list[IndoorReading]:
    ensure_valid_range(start, end, inclusive=False)
    return await repository.list_series(start, end, bucket)


@router.get(
    "/summary",
    response_model=IndoorSummaryOut,
    summary="期間の平均・最高・最低・快適な範囲を外れた時間",
)
async def get_indoor_summary(
    repository: IndoorRepositoryDep,
    settings: SettingsDep,
    start: FromDateTimeQuery,
    end: ToDateTimeQuery,
) -> IndoorSummary:
    ensure_valid_range(start, end, inclusive=False)
    return await summarize_indoor(
        repository, start, end, zone=settings.display_zone, record_interval_min=RECORD_INTERVAL_MIN
    )


@router.get(
    "/outdoor-difference",
    response_model=OutdoorDifferenceOut,
    summary="期間の室内と外の差（区切りごとの平均どうし）",
)
async def get_outdoor_difference(
    indoor: IndoorRepositoryDep,
    weather: WeatherRepositoryDep,
    settings: SettingsDep,
    start: FromDateTimeQuery,
    end: ToDateTimeQuery,
    bucket: Annotated[
        Bucket,
        Query(description="比べる区切り（1h / 1d）。グラフの点と同じ平均どうしで比べる"),
    ],
) -> OutdoorDifference:
    ensure_valid_range(start, end, inclusive=False)
    if bucket is Bucket.RAW:
        # 室内（1分ごと）と外（10分ごと）は記録の時刻がそろわないので、区切りの平均で比べる
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE, detail="'bucket' must be '1h' or '1d'"
        )
    return compare_with_outdoor(
        await indoor.list_series(start, end, bucket),
        await weather.list_series(start, end, bucket, settings.tz_display),
        start=start,
        end=end,
        bucket=bucket,
    )
