"""`/api` 以下のルーター。"""

from fastapi import APIRouter

from co2_monitor.api.routes import conditions, device, indoor, settings, weather

api_router = APIRouter(prefix="/api")
api_router.include_router(indoor.router)
api_router.include_router(weather.router)
api_router.include_router(conditions.router)
api_router.include_router(device.router)
api_router.include_router(settings.router)

__all__ = ["api_router"]
