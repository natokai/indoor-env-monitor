"""起動から API までを、本物の SQLite でつないだテスト。端末と天気の取得元だけを偽物にする。"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import sqlite3
import time
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager, closing
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor import app as app_module
from co2_monitor import sample_app
from co2_monitor.app import create_app
from co2_monitor.config import get_settings
from co2_monitor.integrations.esphome_device import (
    DeviceConnectionError,
    DeviceEndpoint,
    EsphomeSession,
)
from co2_monitor.integrations.weather_client import ObservationHistory, WeatherClient
from co2_monitor.models import (
    MapLocation,
    WeatherCurrent,
    WeatherPlace,
    WeatherSnapshot,
    WeatherSource,
)
from tests.factories import TOKYO_JMA, TOKYO_POINT, make_settings

BASE_URL = "http://localhost:8000"
OBSERVED = dt.datetime(2026, 11, 3, 3, 0, tzinfo=dt.UTC)


class FakeWeatherClient:
    async def fetch(self) -> WeatherSnapshot:
        current = WeatherCurrent(OBSERVED, WeatherSource.JMA, 12.5, 60.0, 100, OBSERVED)
        return WeatherSnapshot(current=current, daily=())


class FakeWeatherSources:
    def __init__(self, http: httpx.AsyncClient, *, time_zone: str) -> None:
        pass

    async def read_link(self, url: str) -> MapLocation:
        return MapLocation(TOKYO_POINT, url, None)

    async def locate(self, source: WeatherSource, location: MapLocation) -> WeatherPlace:
        return WeatherPlace(location.point, TOKYO_JMA, location.url, "東京都千代田区")

    def connect(self, place: WeatherPlace) -> tuple[WeatherClient, ObservationHistory | None]:
        return FakeWeatherClient(), None


@asynccontextmanager
async def silent_device(endpoint: DeviceEndpoint) -> AsyncIterator[EsphomeSession]:
    """いつまでも応答しない端末（起動したときの自動の取り込みが、終わらないままになる）。"""
    await asyncio.Event().wait()
    raise AssertionError("unreachable")
    yield


@asynccontextmanager
async def missing_device(endpoint: DeviceEndpoint) -> AsyncIterator[EsphomeSession]:
    raise DeviceConnectionError("could not connect")
    yield


type StartApp = Callable[[], FastAPI]


@pytest.fixture
def start_app(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> StartApp:
    settings = make_settings(
        database_file=tmp_path / "data" / "monitor.db",
        device_host="device.invalid",
        condition_auto_fill_since="2026-11-01",
    )
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)
    monkeypatch.setattr(app_module, "HttpWeatherSources", FakeWeatherSources)
    monkeypatch.setattr(app_module, "open_session", silent_device)

    def start() -> FastAPI:
        app = create_app()
        app.dependency_overrides[get_settings] = lambda: settings
        return app

    return start


def test_records_survive_a_restart(start_app: StartApp) -> None:
    body = {"condition": "good", "body_temp_c": 36.5, "sleep_hours": 7.0, "memo": "メモ"}
    with TestClient(start_app(), base_url=BASE_URL) as client:
        saved = client.put("/api/conditions/2026-11-03", json=body)
        assert saved.status_code == 200

    with TestClient(start_app(), base_url=BASE_URL) as client:
        query = {"from": "2026-11-03", "to": "2026-11-03"}
        assert client.get("/api/conditions", params=query).json() == [saved.json()]


@pytest.mark.parametrize(
    ("path", "params", "expected"),
    [
        ("/api/indoor/latest", {}, None),
        ("/api/indoor", {"bucket": "raw"}, []),
        ("/api/indoor", {"bucket": "1h"}, []),
        ("/api/indoor", {"bucket": "1d"}, []),
        (
            "/api/indoor/summary",
            {},
            {"co2_ppm": None, "temperature_c": None, "humidity_pct": None},
        ),
        (
            "/api/indoor/outdoor-difference",
            {"bucket": "1h"},
            {"temperature_c": None, "humidity_pct": None},
        ),
        ("/api/device/imports", {}, []),
    ],
)
def test_every_view_works_before_the_first_import(
    start_app: StartApp, path: str, params: dict[str, str], expected: Any
) -> None:
    period = {"from": "2026-11-01T00:00:00+09:00", "to": "2026-11-04T00:00:00+09:00"}
    with TestClient(start_app(), base_url=BASE_URL) as client:
        response = client.get(path, params={**period, **params})
    assert (response.status_code, response.json()) == (200, expected)


def test_the_device_is_read_without_opening_the_page(
    start_app: StartApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(app_module, "open_session", missing_device)
    with TestClient(start_app(), base_url=BASE_URL) as client:
        deadline = time.monotonic() + 5
        while not (logs := client.get("/api/device/imports").json()):
            assert time.monotonic() < deadline, "no import was attempted"
            time.sleep(0.01)
    assert [log["result"] for log in logs] == ["failed"]


def test_starts_without_a_key_and_records_no_failure(
    start_app: StartApp, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    keys: list[str] = []

    async def set_device_key(endpoint: DeviceEndpoint) -> None:
        keys.append(endpoint.encryption_key)

    settings = make_settings(device_api_key=None, database_file=tmp_path / "monitor.db")
    monkeypatch.setattr(app_module, "get_settings", lambda: settings)
    monkeypatch.setattr(app_module, "set_device_key", set_device_key)
    monkeypatch.setattr(app_module, "open_session", missing_device)
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["device_paired"] is False
        assert client.get("/api/device/imports").json() == []

        # 準備が済むと、次の回を待たずにつなぎに行く
        assert client.post("/api/device/pairing").status_code == 200
        deadline = time.monotonic() + 5
        while not (logs := client.get("/api/device/imports").json()):
            assert time.monotonic() < deadline, "no import was attempted"
            time.sleep(0.01)
    assert [log["result"] for log in logs] == ["failed"]

    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["device_paired"] is True
    assert len(keys) == 1


def test_the_import_interval_survives_a_restart(start_app: StartApp) -> None:
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["import_interval_min"] == 10
        body = {"interval_min": 3}
        assert client.put("/api/settings/import-interval", json=body).status_code == 200

    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["import_interval_min"] == 3


def test_the_weather_place_survives_a_restart(start_app: StartApp) -> None:
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/weather/latest").json()["current"] is None
        body = {"source": "jma", "map_url": "https://www.google.com/maps/@35.6812,139.7671,15z"}
        saved = client.put("/api/settings/weather", json=body)
        assert (saved.status_code, saved.json()["map_url"]) == (200, body["map_url"])
        current = client.get("/api/weather/latest").json()["current"]
        assert (current["temperature_c"], current["ts"]) == (12.5, "2026-11-03T03:00:00Z")

    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["weather_place"] == saved.json()


def test_the_indoor_correction_survives_a_restart(start_app: StartApp) -> None:
    body = {"co2_ppm": -30, "temperature_c": -1.2, "humidity_pct": 4}
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.put("/api/settings/indoor-correction", json=body).status_code == 200

    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["indoor_correction"] == body


def test_the_comfort_ranges_survive_a_restart(start_app: StartApp) -> None:
    body = {
        "co2_max_ppm": 800,
        "temperature_min_c": 20.5,
        "temperature_max_c": 24.5,
        "humidity_min_pct": 45,
        "humidity_max_pct": 55,
    }
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.put("/api/settings/comfort-ranges", json=body).status_code == 200

    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/api/settings").json()["comfort_ranges"] == body


def test_sample_mode_shows_every_kind_of_data(start_app: StartApp, tmp_path: Path) -> None:
    now = dt.datetime.now(dt.UTC)
    period = {"from": (now - dt.timedelta(days=30)).isoformat(), "to": now.isoformat()}
    days = {"from": (now - dt.timedelta(days=30)).date().isoformat(), "to": str(now.date())}
    data = tmp_path / "data"
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert not list(data.glob("*sample*"))  # 使うまで作らない

        latest = client.get("/sample/api/indoor/latest").json()
        assert now - dt.datetime.fromisoformat(latest["ts"]) < dt.timedelta(minutes=2)
        summary = client.get("/sample/api/indoor/summary", params=period).json()
        assert all(summary.values())
        hourly = client.get("/sample/api/indoor", params={**period, "bucket": "1h"}).json()
        assert len(hourly) >= 30 * 24
        difference = client.get(
            "/sample/api/indoor/outdoor-difference", params={**period, "bucket": "1h"}
        ).json()
        assert all(difference.values())
        weather = client.get("/sample/api/weather/latest").json()
        assert weather["current"] and weather["today"]
        assert len(client.get("/sample/api/conditions", params=days).json()) > 20
        assert len(client.get("/sample/api/device/imports", params={"limit": 100}).json()) == 100
        settings = client.get("/sample/api/settings").json()
        assert settings["device_paired"] is True
        assert "見本" in settings["weather_place"]["name"]
        assert settings["condition_auto_fill_since"] is None

        # 本物のほうには何も入らない
        assert client.get("/api/indoor/latest").json() is None
        assert client.get("/api/settings").json()["weather_place"] is None

    assert not list(data.glob("*sample*"))
    assert (data / "monitor.db").is_file()


def test_changes_in_sample_mode_do_not_touch_the_real_data(
    start_app: StartApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sample_app, "SAMPLE_SPAN", dt.timedelta(days=1))
    today = dt.datetime.now(dt.timezone(dt.timedelta(hours=9))).date().isoformat()
    query = {"from": today, "to": today}
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/sample/api/conditions", params=query).json() == []
        body = {"condition": "good", "memo": "見本で試した"}
        assert client.put(f"/sample/api/conditions/{today}", json=body).status_code == 200
        interval = client.put("/sample/api/settings/import-interval", json={"interval_min": 3})
        assert interval.status_code == 200
        place = {"source": "jma", "map_url": "https://www.google.com/maps/@35.6812,139.7671,15z"}
        assert client.put("/sample/api/settings/weather", json=place).status_code == 502
        assert client.post("/sample/api/device/pairing").status_code == 502

        assert len(client.get("/sample/api/conditions", params=query).json()) == 1
        assert client.get("/sample/api/settings").json()["import_interval_min"] == 3
        assert "見本で試した" not in client.get("/api/conditions", params=query).text
        assert client.get("/api/settings").json()["import_interval_min"] == 10


def test_sample_data_continues_while_it_is_open(
    start_app: StartApp, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sample_app, "SAMPLE_SPAN", dt.timedelta(days=1))
    tomorrow = dt.datetime.now(dt.UTC) + dt.timedelta(days=1)
    with TestClient(start_app(), base_url=BASE_URL) as client:
        assert client.get("/sample/api/indoor/latest").json()
        monkeypatch.setattr(sample_app, "_utc_now", lambda: tomorrow)
        latest = client.get("/sample/api/indoor/latest").json()

    assert tomorrow - dt.datetime.fromisoformat(latest["ts"]) < dt.timedelta(minutes=2)


def test_the_sample_page_opens_without_the_last_slash(start_app: StartApp) -> None:
    with TestClient(start_app(), base_url=BASE_URL, follow_redirects=False) as client:
        assert client.get("/sample").headers["location"] == "/sample/"


def test_sample_mode_also_refuses_other_sites(start_app: StartApp) -> None:
    with TestClient(start_app(), base_url=BASE_URL) as client:
        response = client.get("/sample/api/settings", headers={"Origin": "https://example.com"})
    assert response.status_code == 403


def test_database_errors_become_503_without_the_stored_values(
    start_app: StartApp, tmp_path: Path, caplog: pytest.LogCaptureFixture
) -> None:
    with TestClient(start_app(), base_url=BASE_URL) as client:
        # 使っている間に表がなくなった（壊れた DB の代わり）
        with closing(sqlite3.connect(tmp_path / "data" / "monitor.db")) as conn:
            conn.execute("DROP TABLE daily_conditions")
        with caplog.at_level(logging.ERROR):
            response = client.put(
                "/api/conditions/2026-10-01", json={"condition": "bad", "memo": "ひみつ"}
            )
    assert response.status_code == 503
    assert response.json() == {"detail": "Database is unavailable"}
    assert "Database error on PUT /api/conditions/2026-10-01" in caplog.text
    assert "ひみつ" not in caplog.text


def test_does_not_start_without_a_usable_database(start_app: StartApp, tmp_path: Path) -> None:
    (tmp_path / "data" / "monitor.db").mkdir(parents=True)

    with (
        pytest.raises(SQLAlchemyError, match="unable to open database file"),
        TestClient(start_app(), base_url=BASE_URL),
    ):
        pass
