"""FastAPI アプリの組み立てと、起動・終了時の処理。"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.routing import APIRoute
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor import __version__
from co2_monitor.api.dependencies import HTTP_422_UNPROCESSABLE
from co2_monitor.api.local_only import LocalOnlyMiddleware, NoFramingMiddleware
from co2_monitor.api.routes import api_router
from co2_monitor.config import (
    ALLOWED_HOSTNAMES,
    CONDITION_CARRY_RETRY_S,
    DAILY_STATS_RETRY_S,
    DEVICE_API_PORT,
    DEVICE_CONNECT_TIMEOUT_S,
    DEVICE_NAME,
    DEVICE_READ_ACTION,
    DEVICE_READ_BATCH,
    DEVICE_REQUEST_TIMEOUT_S,
    FRONTEND_DIST_DIR,
    WEATHER_BACKFILL_DAYS,
    WEATHER_HTTP_TIMEOUT_S,
    Settings,
    get_settings,
)
from co2_monitor.database import Database, open_database
from co2_monitor.integrations.esphome_device import (
    DeviceEndpoint,
    DeviceNotPairedError,
    EsphomeSession,
    open_session,
    set_device_key,
)
from co2_monitor.integrations.weather_sources import HttpWeatherSources
from co2_monitor.repositories import (
    ConditionRepository,
    DailyStatsRepository,
    DeviceImportRepository,
    DeviceKeyRepository,
    ImportIntervalRepository,
    WeatherRepository,
)
from co2_monitor.sample_app import SAMPLE_PATH, create_sample_app, start_sample_mode
from co2_monitor.services.condition_carry_forward import ConditionCarryForwarder
from co2_monitor.services.daily_stats_maintainer import DailyStatsMaintainer
from co2_monitor.services.device_import_scheduler import DeviceImportScheduler
from co2_monitor.services.device_pairing import DevicePairing
from co2_monitor.services.device_sync import DeviceSync
from co2_monitor.services.weather_monitor import WeatherMonitor

logger = logging.getLogger(__name__)


def _device_endpoint(settings: Settings, key: str) -> DeviceEndpoint:
    return DeviceEndpoint(
        host=settings.device_host,
        port=DEVICE_API_PORT,
        encryption_key=key,
        device_name=DEVICE_NAME,
        read_action=DEVICE_READ_ACTION,
        connect_timeout_s=DEVICE_CONNECT_TIMEOUT_S,
        request_timeout_s=DEVICE_REQUEST_TIMEOUT_S,
    )


def _create_device_pairing(database: Database, settings: Settings) -> DevicePairing:
    async def set_key(key: str) -> None:
        await set_device_key(_device_endpoint(settings, key))

    fixed_key = settings.device_api_key
    return DevicePairing(
        DeviceKeyRepository(database),
        fixed_key=None if fixed_key is None else fixed_key.get_secret_value(),
        set_key=set_key,
    )


def _create_device_sync(
    database: Database, settings: Settings, pairing: DevicePairing
) -> DeviceSync:
    @asynccontextmanager
    async def connect() -> AsyncIterator[EsphomeSession]:
        key = await pairing.current_key()
        if key is None:
            raise DeviceNotPairedError
        async with open_session(_device_endpoint(settings, key)) as session:
            yield session

    return DeviceSync(
        store=DeviceImportRepository(database, settings.display_zone),
        connect=connect,
        read_batch=DEVICE_READ_BATCH,
    )


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """DB を開き（なければ作り）、端末からの自動の取り込み（FR-0019）・天気の定期取得（FR-0027）・
    日ごとの集計の確認（DSN-0031）・体調の引き継ぎと空欄の埋め（FR-0041・FR-0042。設定で始めたときだけ）を
    裏で動かす。端末には取り込みのときだけつなぐ。
    """
    settings = get_settings()

    async with (
        open_database(settings.database_file) as database,
        httpx.AsyncClient(timeout=WEATHER_HTTP_TIMEOUT_S) as http,
    ):
        pairing = _create_device_pairing(database, settings)
        device = _create_device_sync(database, settings, pairing)
        import_scheduler = DeviceImportScheduler(device, ImportIntervalRepository(database))
        daily_stats = DailyStatsMaintainer(
            DailyStatsRepository(database, settings.display_zone),
            retry_interval_s=DAILY_STATS_RETRY_S,
        )
        weather = WeatherMonitor(
            HttpWeatherSources(http, time_zone=settings.tz_display),
            WeatherRepository(database),
            zone=settings.display_zone,
            interval_s=settings.weather_interval_min * 60,
            backfill_window=dt.timedelta(days=WEATHER_BACKFILL_DAYS),
        )
        await weather.start()
        await import_scheduler.start()

        app.state.database = database
        app.state.device = device
        app.state.device_pairing = pairing
        app.state.import_scheduler = import_scheduler
        app.state.weather = weather
        sample = start_sample_mode(app.state.sample_app, settings)
        background_tasks = [
            asyncio.create_task(daily_stats.run_until_current(), name="daily-stats"),
        ]
        if settings.condition_auto_fill_since is not None:
            condition_carry = ConditionCarryForwarder(
                ConditionRepository(database),
                zone=settings.display_zone,
                since=settings.condition_auto_fill_since,
                retry_interval_s=CONDITION_CARRY_RETRY_S,
            )
            background_tasks.append(
                asyncio.create_task(condition_carry.run_forever(), name="condition-carry-forward")
            )
        logger.info("Backend started")
        try:
            yield
        finally:
            await sample.close()
            await import_scheduler.stop()
            await weather.stop()
            for task in background_tasks:
                task.cancel()
            await asyncio.gather(*background_tasks, return_exceptions=True)
    logger.info("Backend stopped")


async def _handle_database_error(request: Request, exc: Exception) -> JSONResponse:
    logger.error("Database error on %s %s: %s", request.method, request.url.path, exc)
    return JSONResponse(
        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
        content={"detail": "Database is unavailable"},
    )


async def _handle_invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    """入力の検証エラー。入力値は返さない（NaN など JSON で返せない値で失敗しないように）。"""
    errors = [{key: error[key] for key in ("loc", "msg", "type")} for error in exc.errors()]
    return JSONResponse(status_code=HTTP_422_UNPROCESSABLE, content={"detail": errors})


def _operation_id(route: APIRoute) -> str:
    """OpenAPI の operationId をルート関数名にする（生成される型名を読みやすくする）。"""
    return route.name


def _add_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(SQLAlchemyError, _handle_database_error)
    app.exception_handler(RequestValidationError)(_handle_invalid_request)


def create_app() -> FastAPI:
    app = FastAPI(
        title="室内環境モニター API",
        version=__version__,
        lifespan=lifespan,
        # 組み込みの説明の画面は、外部のサイトから部品を読み込むので使わない
        docs_url=None,
        redoc_url=None,
        generate_unique_id_function=_operation_id,
    )
    app.add_middleware(LocalOnlyMiddleware, allowed_hostnames=ALLOWED_HOSTNAMES)
    # あとに足したものが外側になるので、403 の応答にもヘッダーが付く
    app.add_middleware(NoFramingMiddleware)
    app.include_router(api_router)
    _add_error_handlers(app)

    # 見本モード（FR-0070）。上の、別のサイトからの要求を断る処理は、見本にも効く
    app.state.sample_app = create_sample_app(FRONTEND_DIST_DIR)
    _add_error_handlers(app.state.sample_app)

    @app.get(SAMPLE_PATH, include_in_schema=False)
    async def redirect_to_sample() -> RedirectResponse:
        return RedirectResponse(f"{SAMPLE_PATH}/")

    app.mount(SAMPLE_PATH, app.state.sample_app, name="sample")

    # 画面ファイルの配信（DSN-0003）。API のルートより後に登録する
    if FRONTEND_DIST_DIR.is_dir():
        app.mount("/", StaticFiles(directory=FRONTEND_DIST_DIR, html=True), name="frontend")
    else:
        logger.warning(
            "Frontend build not found at %s; run 'npm run build' in frontend/", FRONTEND_DIST_DIR
        )
    return app
