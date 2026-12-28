"""画面の表示に使う設定と、その変更（DSN-0017）。

変更できるのは、天気の地域（FR-0031）・測定値の補正（FR-0063）・基準値（FR-0065）・取り込みの間隔（FR-0067）。
"""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from co2_monitor.api.dependencies import (
    ComfortRangesRepositoryDep,
    CorrectionRepositoryDep,
    DevicePairingDep,
    ImportSchedulerDep,
    SettingsDep,
    WeatherMonitorDep,
)
from co2_monitor.api.schemas import (
    ComfortRangesIn,
    ComfortRangesOut,
    DisplaySettingsOut,
    ImportInterval,
    IndoorCorrectionIn,
    IndoorCorrectionOut,
    WeatherPlaceErrorOut,
    WeatherPlaceIn,
    WeatherPlaceOut,
)
from co2_monitor.models import (
    ComfortRanges,
    IndoorCorrection,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
)

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("", response_model=DisplaySettingsOut, summary="画面の表示に使う設定")
async def get_display_settings(
    settings: SettingsDep,
    comfort_ranges: ComfortRangesRepositoryDep,
    corrections: CorrectionRepositoryDep,
    pairing: DevicePairingDep,
    scheduler: ImportSchedulerDep,
    weather: WeatherMonitorDep,
) -> DisplaySettingsOut:
    return DisplaySettingsOut(
        comfort_ranges=ComfortRangesOut.model_validate(await comfort_ranges.get()),
        condition_auto_fill_since=settings.condition_auto_fill_since,
        device_paired=await pairing.current_key() is not None,
        import_interval_min=scheduler.interval_min,
        indoor_correction=IndoorCorrectionOut.model_validate(await corrections.get()),
        weather_place=WeatherPlaceOut.from_place(weather.place) if weather.place else None,
    )


@router.put(
    "/weather",
    response_model=WeatherPlaceOut,
    summary="天気の地域と取得元の変更",
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": WeatherPlaceErrorOut},
        status.HTTP_502_BAD_GATEWAY: {"model": WeatherPlaceErrorOut},
    },
)
async def put_weather_place(body: WeatherPlaceIn, weather: WeatherMonitorDep) -> WeatherPlaceOut:
    try:
        place = await weather.change(body.source, body.map_url)
    except WeatherPlaceError as exc:
        unavailable = exc.code is WeatherPlaceErrorCode.UNAVAILABLE
        raise HTTPException(
            status_code=(
                status.HTTP_502_BAD_GATEWAY if unavailable else status.HTTP_400_BAD_REQUEST
            ),
            detail=exc.code.value,
        ) from exc
    return WeatherPlaceOut.from_place(place)


@router.put("/indoor-correction", response_model=IndoorCorrectionOut, summary="測定値の補正の変更")
async def put_indoor_correction(
    body: IndoorCorrectionIn, corrections: CorrectionRepositoryDep
) -> IndoorCorrection:
    correction = body.to_correction()
    await corrections.save(correction)
    return correction


@router.put("/comfort-ranges", response_model=ComfortRangesOut, summary="基準値の変更")
async def put_comfort_ranges(
    body: ComfortRangesIn, comfort_ranges: ComfortRangesRepositoryDep
) -> ComfortRanges:
    ranges = body.to_ranges()
    await comfort_ranges.save(ranges)
    return ranges


@router.put(
    "/import-interval", response_model=ImportInterval, summary="端末から自動で取り込む間隔の変更"
)
async def put_import_interval(
    body: ImportInterval, scheduler: ImportSchedulerDep
) -> ImportInterval:
    await scheduler.change(body.interval_min)
    return body
