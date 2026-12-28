"""ルーターに渡す依存オブジェクト（設定・リポジトリ・端末接続）。"""

from __future__ import annotations

import datetime as dt
from typing import Annotated, Final, cast

from fastapi import Depends, HTTPException, Query, Request
from pydantic import AfterValidator, AwareDatetime

from co2_monitor.config import Settings, get_settings
from co2_monitor.database import Database
from co2_monitor.repositories import (
    ComfortRangesRepository,
    ConditionRepository,
    IndoorCorrectionRepository,
    IndoorReadingRepository,
    WeatherRepository,
)
from co2_monitor.services.device_import_scheduler import DeviceImportScheduler
from co2_monitor.services.device_pairing import DevicePairing
from co2_monitor.services.device_sync import DeviceSync
from co2_monitor.services.weather_monitor import WeatherMonitor

# 入力の検証エラー（FastAPI の検証エラーと同じ番号。定数名が Starlette の版で異なるため数値で持つ）
HTTP_422_UNPROCESSABLE: Final = 422


def get_database(request: Request) -> Database:
    return cast(Database, request.app.state.database)


def get_device(request: Request) -> DeviceSync:
    return cast(DeviceSync, request.app.state.device)


def get_device_pairing(request: Request) -> DevicePairing:
    return cast(DevicePairing, request.app.state.device_pairing)


def get_import_scheduler(request: Request) -> DeviceImportScheduler:
    return cast(DeviceImportScheduler, request.app.state.import_scheduler)


def get_weather_monitor(request: Request) -> WeatherMonitor:
    return cast(WeatherMonitor, request.app.state.weather)


DatabaseDep = Annotated[Database, Depends(get_database)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


def get_indoor_repository(database: DatabaseDep, settings: SettingsDep) -> IndoorReadingRepository:
    return IndoorReadingRepository(database, settings.display_zone)


def get_correction_repository(
    database: DatabaseDep, settings: SettingsDep
) -> IndoorCorrectionRepository:
    return IndoorCorrectionRepository(database, settings.display_zone)


def get_comfort_ranges_repository(
    database: DatabaseDep, settings: SettingsDep
) -> ComfortRangesRepository:
    return ComfortRangesRepository(database, settings.display_zone)


def get_weather_repository(database: DatabaseDep) -> WeatherRepository:
    return WeatherRepository(database)


def get_condition_repository(database: DatabaseDep) -> ConditionRepository:
    return ConditionRepository(database)


DeviceDep = Annotated[DeviceSync, Depends(get_device)]
DevicePairingDep = Annotated[DevicePairing, Depends(get_device_pairing)]
ImportSchedulerDep = Annotated[DeviceImportScheduler, Depends(get_import_scheduler)]
WeatherMonitorDep = Annotated[WeatherMonitor, Depends(get_weather_monitor)]
IndoorRepositoryDep = Annotated[IndoorReadingRepository, Depends(get_indoor_repository)]
CorrectionRepositoryDep = Annotated[IndoorCorrectionRepository, Depends(get_correction_repository)]
ComfortRangesRepositoryDep = Annotated[
    ComfortRangesRepository, Depends(get_comfort_ranges_repository)
]
WeatherRepositoryDep = Annotated[WeatherRepository, Depends(get_weather_repository)]
ConditionRepositoryDep = Annotated[ConditionRepository, Depends(get_condition_repository)]


def _ensure_convertible(value: dt.datetime) -> dt.datetime:
    """表示用のタイムゾーンや前後の日に直しても、扱える年（1〜9999）に収まる日時だけを受ける。"""
    if not dt.MINYEAR < value.year < dt.MAXYEAR:
        raise ValueError(f"year must be between {dt.MINYEAR + 1} and {dt.MAXYEAR - 1}")
    return value


_QueryDateTime = Annotated[AwareDatetime, AfterValidator(_ensure_convertible)]

# 期間の指定。`from` は Python の予約語なので別名で受ける
FromDateTimeQuery = Annotated[
    _QueryDateTime, Query(alias="from", description="開始日時（この時刻を含む。タイムゾーン付き）")
]
ToDateTimeQuery = Annotated[
    _QueryDateTime,
    Query(alias="to", description="終了日時（この時刻を含まない。タイムゾーン付き）"),
]
BeforeDateTimeQuery = Annotated[
    _QueryDateTime | None,
    Query(description="この時刻より前だけを返す（この時刻を含まない。タイムゾーン付き）"),
]
FromDateQuery = Annotated[dt.date, Query(alias="from", description="開始日（この日を含む）")]
ToDateQuery = Annotated[dt.date, Query(alias="to", description="終了日（この日を含む）")]


def ensure_valid_range[T: (dt.datetime, dt.date)](start: T, end: T, *, inclusive: bool) -> None:
    """開始が終了より後なら 422 にする。"""
    invalid = start > end if inclusive else start >= end
    if invalid:
        raise HTTPException(
            status_code=HTTP_422_UNPROCESSABLE,
            detail="'from' must be earlier than 'to'",
        )
