"""REST API（DSN-0017）のテスト。DB と端末は偽物に差し替える。"""

from __future__ import annotations

import datetime as dt
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from co2_monitor.api import dependencies as deps
from co2_monitor.app import create_app
from co2_monitor.config import get_settings
from co2_monitor.models import (
    Bucket,
    ComfortRanges,
    ConditionDetails,
    ConditionEntry,
    DailyCondition,
    DeviceImportLog,
    DevicePairingError,
    DevicePairingErrorCode,
    ImportOutcome,
    IndoorCorrection,
    IndoorReading,
    Metric,
    MetricAggregate,
    OutdoorReading,
    ValueAt,
    WeatherCurrent,
    WeatherDaily,
    WeatherPlace,
    WeatherPlaceError,
    WeatherPlaceErrorCode,
    WeatherSource,
)
from tests.factories import TOKYO_JMA, TOKYO_POINT, make_settings

JST = dt.timezone(dt.timedelta(hours=9))
NOW = dt.datetime(2026, 11, 3, 12, 0, tzinfo=dt.UTC)
BASE_URL = "http://localhost:8000"
DEFAULT_RANGES = {
    "co2_max_ppm": 1000,
    "temperature_min_c": 18.0,
    "temperature_max_c": 28.0,
    "humidity_min_pct": 40,
    "humidity_max_pct": 70,
}


def _aggregate(samples: int, value_sum: float, out_of_range: int) -> MetricAggregate:
    return MetricAggregate(
        samples=samples,
        value_sum=value_sum,
        minimum=ValueAt(value=value_sum / samples - 100, ts=NOW - dt.timedelta(hours=3)),
        maximum=ValueAt(value=value_sum / samples + 100, ts=NOW - dt.timedelta(hours=1)),
        out_of_range=out_of_range,
    )


class FakeIndoorRepository:
    def __init__(self) -> None:
        self.series_calls: list[tuple[Any, ...]] = []
        self.range_calls: list[tuple[dt.datetime, dt.datetime]] = []
        self.day_calls: list[tuple[dt.date, dt.date]] = []

    async def get_latest(self) -> IndoorReading | None:
        return IndoorReading(ts=NOW, co2_ppm=812, temperature_c=22.3, humidity_pct=45.1)

    async def get_latest_measured(self) -> IndoorReading | None:
        return IndoorReading(ts=NOW, co2_ppm=842, temperature_c=23.5, humidity_pct=41.1)

    async def list_series(
        self, start: dt.datetime, end: dt.datetime, bucket: Bucket
    ) -> list[IndoorReading]:
        self.series_calls.append((start, end, bucket))
        return [IndoorReading(ts=start, co2_ppm=None, temperature_c=21.0, humidity_pct=None)]

    async def summarize_range(
        self, start: dt.datetime, end: dt.datetime
    ) -> dict[Metric, MetricAggregate]:
        self.range_calls.append((start, end))
        return {Metric.CO2: _aggregate(samples=60, value_sum=48_000, out_of_range=0)}

    async def summarize_days(
        self, start_day: dt.date, end_day: dt.date
    ) -> dict[Metric, MetricAggregate]:
        self.day_calls.append((start_day, end_day))
        return {Metric.CO2: _aggregate(samples=1440, value_sum=1_440_000, out_of_range=30)}


class FakeCorrectionRepository:
    def __init__(self) -> None:
        self.correction = IndoorCorrection()

    async def get(self) -> IndoorCorrection:
        return self.correction

    async def save(self, correction: IndoorCorrection) -> None:
        self.correction = correction


class FakeComfortRangesRepository:
    def __init__(self) -> None:
        self.ranges = ComfortRanges()

    async def get(self) -> ComfortRanges:
        return self.ranges

    async def save(self, ranges: ComfortRanges) -> None:
        self.ranges = ranges


class FakeWeatherRepository:
    def __init__(self) -> None:
        self.series_calls: list[tuple[Any, ...]] = []

    async def get_latest_current(self) -> WeatherCurrent | None:
        return WeatherCurrent(
            ts=NOW,
            source=WeatherSource.JMA,
            temperature_c=14.2,
            humidity_pct=63.0,
            weather_code=101,
            fetched_at=NOW,
        )

    async def get_daily(self, date: dt.date) -> WeatherDaily | None:
        return None

    async def list_series(
        self, start: dt.datetime, end: dt.datetime, bucket: Bucket, time_zone: str
    ) -> list[OutdoorReading]:
        self.series_calls.append((start, end, bucket, time_zone))
        return [OutdoorReading(ts=start, temperature_c=12.5, humidity_pct=None)]


class FakeWeatherMonitor:
    def __init__(self) -> None:
        self.place: WeatherPlace | None = None
        self.calls: list[tuple[WeatherSource, str | None]] = []
        self.error: WeatherPlaceError | None = None

    async def change(self, source: WeatherSource, map_url: str | None) -> WeatherPlace:
        self.calls.append((source, map_url))
        if self.error is not None:
            raise self.error
        jma = TOKYO_JMA if source is WeatherSource.JMA else None
        self.place = WeatherPlace(TOKYO_POINT, jma, map_url, "東京都千代田区")
        return self.place


class FakeConditionRepository:
    def __init__(self) -> None:
        self.rows: dict[dt.date, DailyCondition] = {}

    async def upsert(self, entry: ConditionEntry) -> DailyCondition:
        row = DailyCondition(
            date=entry.date,
            condition=entry.condition,
            body_temp_c=entry.body_temp_c,
            sleep_hours=entry.sleep_hours,
            memo=entry.memo,
            updated_at=NOW,
        )
        self.rows[entry.date] = row
        return row

    async def list_range(self, start: dt.date, end: dt.date) -> list[DailyCondition]:
        return [row for date, row in sorted(self.rows.items()) if start <= date <= end]

    async def latest_details_before(self, date: dt.date) -> ConditionDetails:
        details = ConditionDetails()
        for row_date, row in sorted(self.rows.items()):
            if row_date < date:
                details = details.updated_by(row.entry)
        return details


class FakeDevice:
    def __init__(self) -> None:
        self.history_calls: list[tuple[int, dt.datetime | None]] = []

    async def list_imports(self, limit: int, before: dt.datetime | None) -> list[DeviceImportLog]:
        self.history_calls.append((limit, before))
        return [
            DeviceImportLog(
                ts=NOW, result=ImportOutcome.OK, readings=60, estimated=2, records_lost=True
            ),
            DeviceImportLog.failed(NOW - dt.timedelta(hours=1)),
        ]


class FakeDevicePairing:
    def __init__(self) -> None:
        self.key: str | None = None
        self.error: DevicePairingErrorCode | None = None

    async def current_key(self) -> str | None:
        return self.key

    async def pair(self) -> None:
        if self.error is not None:
            raise DevicePairingError(self.error)
        self.key = "secret-key"


class FakeImportScheduler:
    def __init__(self) -> None:
        self.interval_min = 10
        self.requested = 0

    def import_now(self) -> None:
        self.requested += 1

    async def change(self, interval_min: int) -> None:
        self.interval_min = interval_min


@pytest.fixture
def indoor() -> FakeIndoorRepository:
    return FakeIndoorRepository()


@pytest.fixture
def corrections() -> FakeCorrectionRepository:
    return FakeCorrectionRepository()


@pytest.fixture
def comfort_ranges() -> FakeComfortRangesRepository:
    return FakeComfortRangesRepository()


@pytest.fixture
def weather() -> FakeWeatherRepository:
    return FakeWeatherRepository()


@pytest.fixture
def conditions() -> FakeConditionRepository:
    return FakeConditionRepository()


@pytest.fixture
def device() -> FakeDevice:
    return FakeDevice()


@pytest.fixture
def pairing() -> FakeDevicePairing:
    return FakeDevicePairing()


@pytest.fixture
def scheduler() -> FakeImportScheduler:
    return FakeImportScheduler()


@pytest.fixture
def monitor() -> FakeWeatherMonitor:
    return FakeWeatherMonitor()


@pytest.fixture
def app(
    indoor: FakeIndoorRepository,
    corrections: FakeCorrectionRepository,
    comfort_ranges: FakeComfortRangesRepository,
    weather: FakeWeatherRepository,
    conditions: FakeConditionRepository,
    device: FakeDevice,
    pairing: FakeDevicePairing,
    scheduler: FakeImportScheduler,
    monitor: FakeWeatherMonitor,
) -> FastAPI:
    app = create_app()
    settings = make_settings()
    app.dependency_overrides = {
        get_settings: lambda: settings,
        deps.get_indoor_repository: lambda: indoor,
        deps.get_correction_repository: lambda: corrections,
        deps.get_comfort_ranges_repository: lambda: comfort_ranges,
        deps.get_weather_repository: lambda: weather,
        deps.get_condition_repository: lambda: conditions,
        deps.get_device: lambda: device,
        deps.get_device_pairing: lambda: pairing,
        deps.get_import_scheduler: lambda: scheduler,
        deps.get_weather_monitor: lambda: monitor,
    }
    return app


@pytest.fixture
def client(app: FastAPI) -> Iterator[TestClient]:
    # lifespan（DB・端末への接続）は動かさない
    yield TestClient(app, base_url=BASE_URL)


def test_indoor_latest(client: TestClient) -> None:
    response = client.get("/api/indoor/latest")

    assert response.status_code == 200
    assert response.json() == {
        "ts": "2026-11-03T12:00:00Z",
        "co2_ppm": 812,
        "temperature_c": 22.3,
        "humidity_pct": 45.1,
    }


def test_indoor_latest_measured_is_the_value_before_the_correction(client: TestClient) -> None:
    assert client.get("/api/indoor/latest/measured").json() == {
        "ts": "2026-11-03T12:00:00Z",
        "co2_ppm": 842,
        "temperature_c": 23.5,
        "humidity_pct": 41.1,
    }


def test_indoor_series_passes_bucket(client: TestClient, indoor: FakeIndoorRepository) -> None:
    response = client.get(
        "/api/indoor",
        params={
            "from": "2026-11-01T00:00:00+09:00",
            "to": "2026-11-03T00:00:00+09:00",
            "bucket": "1h",
        },
    )

    assert response.status_code == 200
    assert indoor.series_calls == [
        (dt.datetime(2026, 11, 1, tzinfo=JST), dt.datetime(2026, 11, 3, tzinfo=JST), Bucket.HOUR)
    ]
    assert response.json()[0]["co2_ppm"] is None


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-11-01T00:00:00", "to": "2026-11-02T00:00:00+09:00"},  # タイムゾーンなし
        {"from": "2026-11-02T00:00:00+09:00", "to": "2026-11-01T00:00:00+09:00"},  # 逆順
        {"from": "2026-11-01T00:00:00+09:00", "to": "2026-11-02T00:00:00+09:00", "bucket": "5m"},
        {"to": "2026-11-02T00:00:00+09:00"},
    ],
)
def test_indoor_series_rejects_invalid_query(client: TestClient, params: dict[str, str]) -> None:
    assert client.get("/api/indoor", params=params).status_code == 422


@pytest.mark.parametrize(
    "params",
    [
        {"from": "0001-01-01T00:00:00Z", "to": "2026-11-02T00:00:00Z"},
        {"from": "2026-11-02T00:00:00Z", "to": "9999-12-31T23:59:59Z"},
    ],
)
@pytest.mark.parametrize(
    "path",
    ["/api/indoor", "/api/indoor/summary", "/api/indoor/outdoor-difference", "/api/weather"],
)
def test_rejects_times_that_cannot_be_converted(
    client: TestClient, path: str, params: dict[str, str]
) -> None:
    # 表示用のタイムゾーンに直すと、扱える年（1〜9999）からはみ出す
    assert client.get(path, params={**params, "bucket": "1d"}).status_code == 422


def test_indoor_summary_merges_full_days_and_edges(
    client: TestClient, indoor: FakeIndoorRepository
) -> None:
    response = client.get(
        "/api/indoor/summary",
        params={"from": "2026-11-01T12:00:00+09:00", "to": "2026-11-03T06:00:00+09:00"},
    )

    assert response.status_code == 200
    # 丸1日（11/2）は日ごとの集計、前後の半端な時間は生データから
    assert indoor.day_calls == [(dt.date(2026, 11, 2), dt.date(2026, 11, 3))]
    assert indoor.range_calls == [
        (dt.datetime(2026, 11, 1, 12, tzinfo=JST), dt.datetime(2026, 11, 2, tzinfo=JST)),
        (dt.datetime(2026, 11, 3, tzinfo=JST), dt.datetime(2026, 11, 3, 6, tzinfo=JST)),
    ]
    body = response.json()
    assert body["temperature_c"] is None
    assert body["humidity_pct"] is None
    co2 = body["co2_ppm"]
    assert co2["average"] == pytest.approx((48_000 * 2 + 1_440_000) / (60 * 2 + 1440))
    assert co2["out_of_range_minutes"] == 30
    assert co2["maximum"] == {"value": 1100.0, "ts": "2026-11-03T11:00:00Z"}
    assert co2["minimum"] == {"value": 700.0, "ts": "2026-11-03T09:00:00Z"}


def test_indoor_summary_rejects_reversed_range(client: TestClient) -> None:
    params = {"from": "2026-11-02T00:00:00+09:00", "to": "2026-11-01T00:00:00+09:00"}

    assert client.get("/api/indoor/summary", params=params).status_code == 422


def test_outdoor_difference_compares_the_same_buckets(
    client: TestClient, indoor: FakeIndoorRepository, weather: FakeWeatherRepository
) -> None:
    params = {"from": "2026-11-02T00:00:00+09:00", "to": "2026-11-03T00:00:00+09:00"}

    response = client.get("/api/indoor/outdoor-difference", params={**params, "bucket": "1h"})

    assert response.status_code == 200
    start = dt.datetime(2026, 11, 2, tzinfo=JST)
    end = dt.datetime(2026, 11, 3, tzinfo=JST)
    assert indoor.series_calls == [(start, end, Bucket.HOUR)]
    assert weather.series_calls == [(start, end, Bucket.HOUR, "Asia/Tokyo")]
    # 偽物は室内 21.0℃・外 12.5℃（同じ区切り）。湿度はどちらも空
    point = {"value": 8.5, "ts": "2026-11-02T00:00:00+09:00"}
    assert response.json() == {
        "temperature_c": {
            "average": 8.5,
            "maximum": point,
            "minimum": point,
            "buckets": 1,
            "minutes": 60,
        },
        "humidity_pct": None,
    }


@pytest.mark.parametrize(
    "params",
    [
        {"bucket": "raw"},  # 記録の時刻がそろわないので比べない
        {},  # 区切りの指定が要る
        {"bucket": "1h", "from": "2026-11-03T00:00:00+09:00"},  # 開始が終了より後
    ],
)
def test_outdoor_difference_rejects_invalid_query(
    client: TestClient, params: dict[str, str]
) -> None:
    query = {"from": "2026-11-02T00:00:00+09:00", "to": "2026-11-03T00:00:00+09:00", **params}

    assert client.get("/api/indoor/outdoor-difference", params=query).status_code == 422


def test_weather_series_passes_bucket_and_time_zone(
    client: TestClient, weather: FakeWeatherRepository
) -> None:
    response = client.get(
        "/api/weather",
        params={
            "from": "2026-01-01T00:00:00+09:00",
            "to": "2026-11-03T00:00:00+09:00",
            "bucket": "1d",
        },
    )

    assert response.status_code == 200
    _, _, bucket, time_zone = weather.series_calls[0]
    assert bucket is Bucket.DAY
    assert time_zone == "Asia/Tokyo"
    assert response.json() == [
        {"ts": "2026-01-01T00:00:00+09:00", "temperature_c": 12.5, "humidity_pct": None}
    ]


def test_weather_latest_without_daily(client: TestClient) -> None:
    response = client.get("/api/weather/latest")

    assert response.status_code == 200
    body = response.json()
    assert body["current"]["source"] == "jma"
    assert body["current"]["weather_code"] == 101
    assert body["today"] is None


def test_put_condition_then_list(client: TestClient) -> None:
    response = client.put(
        "/api/conditions/2026-11-03",
        json={"condition": "good", "body_temp_c": 36.54, "sleep_hours": 7.0, "memo": "  "},
    )
    assert response.status_code == 200
    assert response.json()["body_temp_c"] == 36.5  # 小数1桁に丸める
    assert response.json()["memo"] is None

    # 同じ日付は上書き
    client.put("/api/conditions/2026-11-03", json={"condition": "bad"})
    listed = client.get("/api/conditions", params={"from": "2026-11-01", "to": "2026-11-03"})
    assert [row["condition"] for row in listed.json()] == ["bad"]


@pytest.fixture
def auto_fill(app: FastAPI) -> None:
    """体調の自動の記録を 2020-01-06 から始めた設定にする。"""
    settings = make_settings(condition_auto_fill_since="2020-01-06")
    app.dependency_overrides[get_settings] = lambda: settings


def test_put_condition_keeps_blanks_by_default(client: TestClient) -> None:
    client.put("/api/conditions/2020-01-07", json={"condition": "good", "body_temp_c": 36.5})

    response = client.put("/api/conditions/2020-01-08", json={"condition": "normal"})
    assert response.json()["body_temp_c"] is None


@pytest.mark.usefixtures("auto_fill")
def test_put_condition_fills_blanks_from_earlier_records(client: TestClient) -> None:
    client.put(
        "/api/conditions/2020-01-06",
        json={"condition": "good", "body_temp_c": 36.5, "sleep_hours": 6.5, "memo": "特になし"},
    )
    client.put("/api/conditions/2020-01-07", json={"condition": "normal", "sleep_hours": 8.0})

    # 空の体温・メモは 1/6 の値、空の睡眠は 1/7 の値で埋め、入れたメモは変えない（FR-0042）
    response = client.put("/api/conditions/2020-01-08", json={"condition": "bad", "memo": "頭痛"})
    assert response.status_code == 200
    body = response.json()
    assert (body["condition"], body["body_temp_c"], body["sleep_hours"], body["memo"]) == (
        "bad",
        36.5,
        8.0,
        "頭痛",
    )


@pytest.mark.usefixtures("auto_fill")
def test_put_condition_does_not_fill_before_the_fill_start(client: TestClient) -> None:
    client.put("/api/conditions/2020-01-04", json={"condition": "good", "body_temp_c": 36.5})

    response = client.put("/api/conditions/2020-01-05", json={"condition": "normal"})
    assert response.json()["body_temp_c"] is None


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"condition": "excellent"},
        {"condition": "good", "body_temp_c": 33.9},
        {"condition": "good", "body_temp_c": 42.1},
        {"condition": "good", "sleep_hours": -1},
        {"condition": "good", "sleep_hours": 24.1},
        {"condition": "good", "memo": "あ" * 501},
    ],
)
def test_put_condition_rejects_invalid_body(client: TestClient, body: dict[str, Any]) -> None:
    assert client.put("/api/conditions/2026-11-03", json=body).status_code == 422


def test_an_invalid_number_is_reported_without_repeating_the_input(client: TestClient) -> None:
    # NaN は JSON で返せないので、入力値を応答に含めると 500 になる
    response = client.put(
        "/api/conditions/2026-11-03",
        content='{"condition": "good", "body_temp_c": NaN, "memo": 12345}',
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert [error["loc"] for error in response.json()["detail"]] == [
        ["body", "body_temp_c"],
        ["body", "memo"],
    ]
    assert "12345" not in response.text


def test_device_imports_tell_when_and_how_they_ended(client: TestClient) -> None:
    response = client.get("/api/device/imports")

    assert response.status_code == 200
    assert response.json() == [
        {"ts": "2026-11-03T12:00:00Z", "result": "ok", "records_lost": True},
        {"ts": "2026-11-03T11:00:00Z", "result": "failed", "records_lost": False},
    ]


def test_device_imports_continue_from_the_last_row(client: TestClient, device: FakeDevice) -> None:
    client.get("/api/device/imports", params={"limit": 50})
    client.get("/api/device/imports", params={"limit": 50, "before": "2026-11-03T12:00:00.000001Z"})

    assert device.history_calls == [(50, None), (50, NOW + dt.timedelta(microseconds=1))]


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"before": "2026-11-03T12:00:00"},  # タイムゾーンがない
        {"before": "0001-01-01T00:00:00Z"},
        {"before": "yesterday"},
    ],
)
def test_device_imports_reject_bad_parameters(
    client: TestClient, device: FakeDevice, params: dict[str, Any]
) -> None:
    assert client.get("/api/device/imports", params=params).status_code == 422
    assert device.history_calls == []


def test_a_device_is_paired_and_read_at_once(
    client: TestClient, pairing: FakeDevicePairing, scheduler: FakeImportScheduler
) -> None:
    assert client.get("/api/settings").json()["device_paired"] is False

    response = client.post("/api/device/pairing")

    assert (response.status_code, response.json()) == (200, {"device_paired": True})
    assert scheduler.requested == 1
    settings = client.get("/api/settings")
    assert settings.json()["device_paired"] is True
    assert "secret-key" not in response.text + settings.text  # 鍵は画面に渡さない


@pytest.mark.parametrize(
    ("code", "status_code"), [("unreachable", 502), ("key_mismatch", 409), ("window_closed", 409)]
)
def test_a_failed_pairing_tells_why(
    client: TestClient,
    pairing: FakeDevicePairing,
    scheduler: FakeImportScheduler,
    code: str,
    status_code: int,
) -> None:
    pairing.error = DevicePairingErrorCode(code)

    response = client.post("/api/device/pairing")

    assert (response.status_code, response.json()) == (status_code, {"detail": code})
    assert scheduler.requested == 0


def test_another_site_cannot_pair_a_device(client: TestClient, pairing: FakeDevicePairing) -> None:
    response = client.post("/api/device/pairing", headers={"Origin": "https://example.com"})

    assert response.status_code == 403
    assert pairing.key is None


def test_the_api_only_pairs_and_reads_the_import_history(app: FastAPI) -> None:
    paths = {path: set(ops) for path, ops in app.openapi()["paths"].items() if "/device" in path}

    assert paths == {"/api/device/imports": {"get"}, "/api/device/pairing": {"post"}}


# --- 画面の表示に使う設定 ---------------------------------------------------------


def test_settings_are_empty_by_default(client: TestClient) -> None:
    assert client.get("/api/settings").json() == {
        "comfort_ranges": DEFAULT_RANGES,
        "condition_auto_fill_since": None,
        "device_paired": False,
        "import_interval_min": 10,
        "indoor_correction": {"co2_ppm": 0, "temperature_c": 0.0, "humidity_pct": 0},
        "weather_place": None,
    }


@pytest.mark.usefixtures("auto_fill")
def test_settings_report_the_auto_fill_start(client: TestClient) -> None:
    assert client.get("/api/settings").json()["condition_auto_fill_since"] == "2020-01-06"


def test_changes_the_weather_place(client: TestClient, monitor: FakeWeatherMonitor) -> None:
    body = {"source": "jma", "map_url": "https://www.google.com/maps/@35.6812,139.7671,15z"}
    expected = {
        "source": "jma",
        "name": "東京都千代田区",
        "map_url": body["map_url"],
        "area_name": "東京都 東京地方",
        "station_name": "東京",
    }

    response = client.put("/api/settings/weather", json=body)

    # 座標は返さない。画面には場所の名前を出す
    assert (response.status_code, response.json()) == (200, expected)
    assert monitor.calls == [(WeatherSource.JMA, body["map_url"])]
    assert client.get("/api/settings").json()["weather_place"] == expected


def test_changes_only_the_weather_source(client: TestClient, monitor: FakeWeatherMonitor) -> None:
    response = client.put("/api/settings/weather", json={"source": "open_meteo"})

    assert response.json() == {
        "source": "open_meteo",
        "name": "東京都千代田区",
        "map_url": None,
        "area_name": None,
        "station_name": None,
    }
    assert monitor.calls == [(WeatherSource.OPEN_METEO, None)]


@pytest.mark.parametrize(
    ("code", "status_code"),
    [
        (WeatherPlaceErrorCode.LINK_REQUIRED, 400),
        (WeatherPlaceErrorCode.UNSUPPORTED_LINK, 400),
        (WeatherPlaceErrorCode.NO_COORDINATES, 400),
        (WeatherPlaceErrorCode.OUTSIDE_JAPAN, 400),
        (WeatherPlaceErrorCode.UNAVAILABLE, 502),
    ],
)
def test_reports_why_the_weather_place_was_not_changed(
    client: TestClient, monitor: FakeWeatherMonitor, code: WeatherPlaceErrorCode, status_code: int
) -> None:
    monitor.error = WeatherPlaceError(code)

    response = client.put("/api/settings/weather", json={"source": "jma", "map_url": "x"})

    assert (response.status_code, response.json()) == (status_code, {"detail": code.value})


@pytest.mark.parametrize(
    "body", [{}, {"source": "tenki"}, {"source": "jma", "map_url": "x" * 4097}]
)
def test_rejects_an_invalid_weather_place(
    client: TestClient, monitor: FakeWeatherMonitor, body: dict[str, str]
) -> None:
    assert client.put("/api/settings/weather", json=body).status_code == 422
    assert monitor.calls == []


def test_rejects_a_weather_place_from_another_site(
    client: TestClient, monitor: FakeWeatherMonitor
) -> None:
    response = client.put(
        "/api/settings/weather",
        json={"source": "open_meteo"},
        headers={"Origin": "https://evil.example"},
    )

    assert response.status_code == 403
    assert monitor.calls == []


def test_changes_the_indoor_correction(client: TestClient) -> None:
    body = {"co2_ppm": -30, "temperature_c": -1.2, "humidity_pct": 4}

    response = client.put("/api/settings/indoor-correction", json=body)

    assert (response.status_code, response.json()) == (200, body)
    assert client.get("/api/settings").json()["indoor_correction"] == body


def test_rounds_the_temperature_correction_to_a_tenth(client: TestClient) -> None:
    body = {"co2_ppm": 0, "temperature_c": -1.26, "humidity_pct": 0}
    response = client.put("/api/settings/indoor-correction", json=body)
    assert response.json()["temperature_c"] == -1.3


@pytest.mark.parametrize(
    "change",
    [
        '"co2_ppm": 1001',
        '"co2_ppm": 0.5',
        '"temperature_c": -10.1',
        '"temperature_c": NaN',
        '"temperature_c": null',
        '"humidity_pct": 31',
        '"humidity_pct": "abc"',
    ],
)
def test_rejects_an_invalid_indoor_correction(
    client: TestClient, corrections: FakeCorrectionRepository, change: str
) -> None:
    # 同じ名前が2つあれば、あとの値が使われる
    body = '{"co2_ppm": 0, "temperature_c": 0, "humidity_pct": 0, ' + change + "}"
    response = client.put(
        "/api/settings/indoor-correction",
        content=body,
        headers={"Content-Type": "application/json"},
    )
    assert response.status_code == 422
    assert corrections.correction == IndoorCorrection()


def test_the_indoor_correction_needs_every_item(client: TestClient) -> None:
    body = {"temperature_c": -1.0}
    assert client.put("/api/settings/indoor-correction", json=body).status_code == 422


def test_changes_the_comfort_ranges(client: TestClient) -> None:
    body = {
        "co2_max_ppm": 800,
        "temperature_min_c": 20.5,
        "temperature_max_c": 24.5,
        "humidity_min_pct": 45,
        "humidity_max_pct": 55,
    }

    response = client.put("/api/settings/comfort-ranges", json=body)

    assert (response.status_code, response.json()) == (200, body)
    assert client.get("/api/settings").json()["comfort_ranges"] == body


@pytest.mark.parametrize(
    "change",
    [
        '"co2_max_ppm": -1',
        '"co2_max_ppm": 40001',
        '"co2_max_ppm": 999.5',
        '"temperature_min_c": -10.1',
        '"temperature_max_c": 60.1',
        '"temperature_max_c": NaN',
        '"temperature_max_c": null',
        '"temperature_min_c": 28',
        '"temperature_min_c": 27.96',  # 小数1桁にすると、上限と同じになる
        '"humidity_min_pct": -1',
        '"humidity_max_pct": 101',
        '"humidity_max_pct": 40',
        '"humidity_max_pct": "abc"',
    ],
)
def test_rejects_invalid_comfort_ranges(
    client: TestClient, comfort_ranges: FakeComfortRangesRepository, change: str
) -> None:
    # 同じ名前が2つあれば、あとの値が使われる
    body = json.dumps(DEFAULT_RANGES).removesuffix("}") + f", {change}}}"
    response = client.put(
        "/api/settings/comfort-ranges", content=body, headers={"Content-Type": "application/json"}
    )
    assert response.status_code == 422
    assert comfort_ranges.ranges == ComfortRanges()


@pytest.mark.parametrize("missing", list(DEFAULT_RANGES))
def test_the_comfort_ranges_need_every_item(client: TestClient, missing: str) -> None:
    body = {key: value for key, value in DEFAULT_RANGES.items() if key != missing}
    assert client.put("/api/settings/comfort-ranges", json=body).status_code == 422


@pytest.mark.parametrize("minutes", [1, 7, 60])
def test_changes_the_import_interval(client: TestClient, minutes: int) -> None:
    response = client.put("/api/settings/import-interval", json={"interval_min": minutes})

    assert (response.status_code, response.json()) == (200, {"interval_min": minutes})
    assert client.get("/api/settings").json()["import_interval_min"] == minutes


@pytest.mark.parametrize(
    "body", [{}, *({"interval_min": value} for value in [0, 61, -1, 1.5, None, "often"])]
)
def test_rejects_an_invalid_import_interval(
    client: TestClient, scheduler: FakeImportScheduler, body: dict[str, Any]
) -> None:
    assert client.put("/api/settings/import-interval", json=body).status_code == 422
    assert scheduler.interval_min == 10


# --- 別のサイトからの要求を断る（DSN-0120） ----------------------------------------------


@pytest.mark.parametrize("host", ["evil.example", "evil.example:8000", "localhost.evil.example"])
def test_rejects_requests_addressed_to_another_host(client: TestClient, host: str) -> None:
    assert client.get("/api/conditions", headers={"Host": host}).status_code == 403


@pytest.mark.parametrize(
    "origin", ["https://evil.example", "http://localhost.evil.example", "null", "http://["]
)
def test_rejects_operations_from_another_site(
    client: TestClient, scheduler: FakeImportScheduler, origin: str
) -> None:
    response = client.put(
        "/api/settings/import-interval", json={"interval_min": 1}, headers={"Origin": origin}
    )

    assert response.status_code == 403
    assert scheduler.interval_min == 10


@pytest.mark.parametrize("origin", ["http://localhost:8000", "http://127.0.0.1:5173"])
def test_accepts_operations_from_this_computer(
    client: TestClient, scheduler: FakeImportScheduler, origin: str
) -> None:
    response = client.put(
        "/api/settings/import-interval", json={"interval_min": 1}, headers={"Origin": origin}
    )

    assert response.status_code == 200
    assert scheduler.interval_min == 1


@pytest.mark.parametrize(
    ("path", "headers", "status_code"),
    [
        ("/api/settings", {}, 200),
        ("/no-such-page", {}, 404),
        ("/api/settings", {"Host": "evil.example"}, 403),
    ],
)
def test_every_response_forbids_framing(
    client: TestClient, path: str, headers: dict[str, str], status_code: int
) -> None:
    response = client.get(path, headers=headers)

    assert response.status_code == status_code
    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_the_page_itself_forbids_framing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    (tmp_path / "index.html").write_text("<!doctype html>", encoding="utf-8")
    monkeypatch.setattr("co2_monitor.app.FRONTEND_DIST_DIR", tmp_path)

    response = TestClient(create_app(), base_url=BASE_URL).get("/")

    assert response.status_code == 200
    assert response.headers["Content-Security-Policy"] == "frame-ancestors 'none'"
    assert response.headers["X-Frame-Options"] == "DENY"
