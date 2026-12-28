"""テストで使う設定を作る。"""

from __future__ import annotations

import base64
from typing import Any, Final

from co2_monitor.config import Settings
from co2_monitor.models import GeoPoint, JmaPlace

TEST_API_KEY: Final = base64.b64encode(bytes(range(32))).decode()

TOKYO_POINT: Final = GeoPoint(latitude=35.681, longitude=139.767)
TOKYO_JMA: Final = JmaPlace(
    office_code="130000",
    area_code="130010",
    forecast_temp_code="44132",
    amedas_code="44132",
    area_name="東京都 東京地方",
    station_name="東京",
)


def make_settings(**overrides: Any) -> Settings:
    """.env を読まない設定。"""
    values: dict[str, Any] = {
        "device_api_key": TEST_API_KEY,
        **overrides,
    }
    return Settings(_env_file=None, **values)
