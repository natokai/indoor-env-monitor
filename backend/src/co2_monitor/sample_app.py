"""見本モード（DSN-0111 / FR-0070）：端末がなくても、架空の値ですべての画面を試せる。

`/sample/` で同じ画面を、`/sample/api` で同じ API を動かす。DB は本物とは別のファイルで、
初めて開いたときに作り、バックエンドを終わるときに消す。端末と天気の取得元には通信しない。
"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

from fastapi import Depends, FastAPI, Request
from fastapi.responses import FileResponse

from co2_monitor.api.routes import api_router
from co2_monitor.config import Settings, get_settings
from co2_monitor.database import Database
from co2_monitor.integrations.esphome_device import DeviceNotPairedError, EsphomeSession
from co2_monitor.models import (
    DeviceImportLog,
    DevicePairingError,
    DevicePairingErrorCode,
    ImportOutcome,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSource,
)
from co2_monitor.repositories import (
    DailyStatsRepository,
    DeviceImportRepository,
    ImportIntervalRepository,
)
from co2_monitor.repositories.sample import SampleRepository, SampleRows
from co2_monitor.services import sample_data
from co2_monitor.services.device_import_scheduler import DeviceImportScheduler
from co2_monitor.services.device_sync import DeviceSync

logger = logging.getLogger(__name__)

SAMPLE_PATH: Final = "/sample"
# 見本の記録の長さ。30日の表示と、その前の30日との比較ができ、体調を数か月さかのぼれる長さ
SAMPLE_SPAN: Final = dt.timedelta(days=90)
IMPORT_LOG_SPAN: Final = dt.timedelta(days=3)
IMPORT_INTERVAL: Final = dt.timedelta(minutes=10)
# 続きの値を足す間隔（端末の記録と同じ1分）
TOP_UP_INTERVAL: Final = dt.timedelta(minutes=1)


def _utc_now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


class SampleWeather:
    """天気の設定（services.weather_monitor.WeatherMonitor の代わり）。見本では変えられない。"""

    place: Final[WeatherPlace] = sample_data.SAMPLE_PLACE

    async def change(self, source: WeatherSource, map_url: str | None) -> WeatherPlace:
        raise WeatherPlaceError(WeatherPlaceErrorCode.UNAVAILABLE)


class SamplePairing:
    """端末の準備（services.device_pairing.DevicePairing の代わり）。済んでいるように見せる。"""

    async def current_key(self) -> str:
        return "sample"

    async def pair(self) -> None:
        raise DevicePairingError(DevicePairingErrorCode.UNREACHABLE)


@asynccontextmanager
async def _no_device() -> AsyncIterator[EsphomeSession]:
    raise DeviceNotPairedError
    yield


class SampleMode:
    """見本の DB。使われるまで何も作らない。"""

    def __init__(self, database_file: Path, zone: ZoneInfo) -> None:
        # 本物の DB と同じフォルダの、別の名前のファイル
        self._file = database_file.with_name(f"{database_file.stem}-sample.db")
        self._zone = zone
        self._database: Database | None = None
        self._filled_until = dt.datetime.min.replace(tzinfo=dt.UTC)
        self._preparing = asyncio.Lock()

    async def prepare(self, app: FastAPI) -> None:
        """初めて使うときに DB を作り、その後は、いままでの続きの値を足す。"""
        async with self._preparing:
            now = _utc_now()
            if self._database is None:
                await self._create(app, now)
            elif now - self._filled_until >= TOP_UP_INTERVAL:
                await self._fill(self._database, self._filled_until, now, refresh_stats=True)

    async def close(self) -> None:
        if self._database is not None:
            await self._database.close()
            self._database = None
        self._delete_files()

    async def _create(self, app: FastAPI, now: dt.datetime) -> None:
        self._delete_files()  # 途中で止められたときの残り
        database = Database(self._file)
        try:
            await database.create_tables()
            await self._fill(database, now - SAMPLE_SPAN, now, refresh_stats=False)
            await DailyStatsRepository(database, self._zone).rebuild_if_stale()
        except BaseException:
            await database.close()
            raise
        device = DeviceSync(
            store=DeviceImportRepository(database, self._zone), connect=_no_device, read_batch=1
        )
        app.state.database = database
        app.state.device = device
        app.state.device_pairing = SamplePairing()
        # start() を呼ばないので、間隔の設定だけができて、取り込みは動かない
        app.state.import_scheduler = DeviceImportScheduler(
            device, ImportIntervalRepository(database)
        )
        app.state.weather = SampleWeather()
        self._database = database
        logger.info("Prepared the sample data")

    async def _fill(
        self, database: Database, after: dt.datetime, until: dt.datetime, *, refresh_stats: bool
    ) -> None:
        # 値の計算で、本物の画面の応答を待たせない
        rows = await asyncio.to_thread(self._make_rows, after, until)
        await SampleRepository(database, self._zone).add(rows, refresh_stats=refresh_stats)
        self._filled_until = until

    def _make_rows(self, after: dt.datetime, until: dt.datetime) -> SampleRows:
        first_day = after.astimezone(self._zone).date()
        today = until.astimezone(self._zone).date()
        imports_after = max(after, until - IMPORT_LOG_SPAN)
        # 今日の体調は、見ている人が記録できるように空けておく
        past_days = [first_day + dt.timedelta(days=n) for n in range((today - first_day).days)]
        conditions = [sample_data.condition_entry(day) for day in past_days]
        return SampleRows(
            readings=sample_data.indoor_readings(after, until, self._zone),
            weather=sample_data.weather_observations(after, until, self._zone),
            forecasts=[
                sample_data.daily_forecast(today + dt.timedelta(days=n), until) for n in range(3)
            ],
            imports=[
                DeviceImportLog(
                    ts=ts, result=ImportOutcome.OK, readings=10, estimated=0, records_lost=False
                )
                for ts in sample_data.times(imports_after, until, IMPORT_INTERVAL)
            ],
            conditions=[entry for entry in conditions if entry is not None],
        )

    def _delete_files(self) -> None:
        for suffix in ("", "-wal", "-shm"):
            self._file.with_name(self._file.name + suffix).unlink(missing_ok=True)


def create_sample_app(frontend_dir: Path) -> FastAPI:
    """本物と同じ API と画面を、見本の DB で動かすアプリ。

    `/sample` に置き、start_sample_mode で始める。
    """
    app = FastAPI(openapi_url=None)

    async def prepare(request: Request) -> None:
        mode: SampleMode = request.app.state.mode
        await mode.prepare(app)

    def sample_settings(request: Request) -> Settings:
        settings: Settings = request.app.state.settings
        return settings

    app.include_router(api_router, dependencies=[Depends(prepare)])
    app.dependency_overrides[get_settings] = sample_settings

    if frontend_dir.is_dir():

        @app.get("/", include_in_schema=False)
        async def sample_page() -> FileResponse:
            return FileResponse(frontend_dir / "index.html")

    return app


def start_sample_mode(app: FastAPI, settings: Settings) -> SampleMode:
    mode = SampleMode(settings.database_file, settings.display_zone)
    app.state.mode = mode
    # 体調の自動の記録（FR-0041・FR-0042）は、見本では使わない
    app.state.settings = settings.model_copy(update={"condition_auto_fill_since": None})
    return mode
