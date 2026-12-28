"""気象庁の天気予報・アメダスの解釈（DSN-0072）のテスト。

応答の例は 2026-11-15 に取得した実物（東京都の 17時の発表、アメダス「東京」）を短くしたもの。
11時の発表の例は、同じ形で今日の日中の最高気温と、6時間ごとの降水確率を入れたもの（実際の発表ではない）。

出典：気象庁ホームページ（https://www.jma.go.jp/bosai/forecast/ と
https://www.jma.go.jp/bosai/amedas/）のデータを加工して作成。利用条件は THIRD_PARTY_NOTICES.md。
"""

from __future__ import annotations

import datetime as dt
import logging
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from co2_monitor.integrations.jma import (
    AMEDAS_LATEST_TIME_URL,
    JST,
    JmaClient,
    JmaForecast,
    amedas_blocks_between,
    amedas_point_url,
    build_snapshot,
    parse_amedas_block,
    parse_amedas_point,
    parse_forecast,
    parse_latest_time,
)
from co2_monitor.integrations.weather_client import WeatherFetchError
from co2_monitor.models import OutdoorReading, WeatherSource

AREA = "130010"  # 東京地方
TEMP_POINT = "44132"  # 東京（予報の気温の地点）
AMEDAS = "44132"  # 東京（アメダス）

NOV_15 = dt.date(2026, 11, 15)
NOV_16 = dt.date(2026, 11, 16)
NOV_17 = dt.date(2026, 11, 17)


def jst(day: int, hour: int, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=JST)


def forecast_17h() -> list[Any]:
    """17時の発表：今日の気温はなく、明日の朝の最低（0時）と日中の最高（9時）だけ。"""
    return [
        {
            "publishingOffice": "気象庁",
            "reportDatetime": "2026-11-15T17:00:00+09:00",
            "timeSeries": [
                {
                    "timeDefines": [
                        "2026-11-15T17:00:00+09:00",
                        "2026-11-16T00:00:00+09:00",
                        "2026-11-17T00:00:00+09:00",
                    ],
                    "areas": [
                        {
                            "area": {"name": "東京地方", "code": "130010"},
                            "weatherCodes": ["313", "111", "212"],
                            "weathers": [
                                "雨　夜遅く　から　くもり",
                                "晴れ　夕方　から　くもり",
                                "くもり　時々　晴れ　所により　夜　雨",
                            ],
                        },
                        {
                            "area": {"name": "伊豆諸島北部", "code": "130020"},
                            "weatherCodes": ["313", "201", "214"],
                        },
                    ],
                },
                {
                    "timeDefines": [
                        "2026-11-15T18:00:00+09:00",
                        "2026-11-16T00:00:00+09:00",
                        "2026-11-16T06:00:00+09:00",
                        "2026-11-16T12:00:00+09:00",
                        "2026-11-16T18:00:00+09:00",
                    ],
                    "areas": [
                        {
                            "area": {"name": "東京地方", "code": "130010"},
                            "pops": ["50", "0", "0", "0", "10"],
                        },
                        {
                            "area": {"name": "伊豆諸島北部", "code": "130020"},
                            "pops": ["60", "10", "10", "10", "10"],
                        },
                    ],
                },
                {
                    "timeDefines": ["2026-11-16T00:00:00+09:00", "2026-11-16T09:00:00+09:00"],
                    "areas": [
                        {"area": {"name": "東京", "code": "44132"}, "temps": ["11", "19"]},
                        {"area": {"name": "大島", "code": "44172"}, "temps": ["15", "18"]},
                    ],
                },
            ],
        },
        {"publishingOffice": "気象庁", "reportDatetime": "2026-11-15T17:00:00+09:00"},
    ]


def forecast_11h() -> list[Any]:
    """11時の発表：今日の日中の最高（9時）があり、発表日の0時の値は朝の最低気温ではない。"""
    payload = forecast_17h()
    report = payload[0]
    report["reportDatetime"] = "2026-11-15T11:00:00+09:00"
    weather, pops, temps = report["timeSeries"]
    weather["timeDefines"][0] = "2026-11-15T11:00:00+09:00"
    pops["timeDefines"] = [
        "2026-11-15T12:00:00+09:00",
        "2026-11-15T18:00:00+09:00",
        "2026-11-16T00:00:00+09:00",
        "2026-11-16T06:00:00+09:00",
        "2026-11-16T12:00:00+09:00",
        "2026-11-16T18:00:00+09:00",
    ]
    pops["areas"][0]["pops"] = ["20", "30", "10", "0", "0", "10"]
    pops["areas"][1]["pops"] = ["90", "90", "90", "90", "90", "90"]
    temps["timeDefines"] = [
        "2026-11-15T09:00:00+09:00",
        "2026-11-15T00:00:00+09:00",
        "2026-11-16T00:00:00+09:00",
        "2026-11-16T09:00:00+09:00",
    ]
    temps["areas"][0]["temps"] = ["18", "18", "11", "20"]
    temps["areas"][1]["temps"] = ["17", "17", "15", "18"]
    return payload


def amedas_point() -> dict[str, Any]:
    """アメダス「東京」の 18時台のファイル（20261115_18.json）の一部。"""
    return {
        "20261115183000": {"temp": [12.3, 0], "humidity": [93, 0], "precipitation10m": [0.0, 0]},
        "20261115184000": {"temp": [12.3, 0], "humidity": [94, 0], "precipitation10m": [0.0, 0]},
        "20261115185000": {"temp": [12.4, 0], "humidity": [94, 0], "precipitation10m": [0.5, 0]},
    }


# --- 天気予報 -------------------------------------------------------------------


def test_parse_forecast_17h() -> None:
    forecast = parse_forecast(forecast_17h(), area_code=AREA, forecast_temp_code=TEMP_POINT)

    assert forecast.weather_codes == {NOV_15: 313, NOV_16: 111, NOV_17: 212}
    assert forecast.precip_prob_max == {NOV_15: 50, NOV_16: 10}
    # 今日の気温は出ていない。明日の朝の最低と日中の最高だけ
    assert forecast.temp_max_c == {NOV_16: 19.0}
    assert forecast.temp_min_c == {NOV_16: 11.0}


def test_parse_forecast_11h_ignores_the_report_day_midnight_temperature() -> None:
    forecast = parse_forecast(forecast_11h(), area_code=AREA, forecast_temp_code=TEMP_POINT)

    assert forecast.temp_max_c == {NOV_15: 18.0, NOV_16: 20.0}
    assert forecast.temp_min_c == {NOV_16: 11.0}  # 発表日（15日）の0時の 18 は使わない
    # 6時間ごとの降水確率の、その日のうち予報に残っている時間帯の最大
    assert forecast.precip_prob_max == {NOV_15: 30, NOV_16: 10}


def test_parse_forecast_uses_only_the_configured_area_and_point() -> None:
    forecast = parse_forecast(forecast_11h(), area_code="130020", forecast_temp_code="44172")

    assert forecast.weather_codes == {NOV_15: 313, NOV_16: 201, NOV_17: 214}
    assert forecast.precip_prob_max == {NOV_15: 90, NOV_16: 90}
    assert forecast.temp_max_c == {NOV_15: 17.0, NOV_16: 18.0}
    assert forecast.temp_min_c == {NOV_16: 15.0}


def test_parse_forecast_skips_blank_values() -> None:
    payload = forecast_17h()
    payload[0]["timeSeries"][1]["areas"][0]["pops"] = ["", "", "", "", "10"]
    payload[0]["timeSeries"][2]["areas"][0]["temps"] = ["", "19"]

    forecast = parse_forecast(payload, area_code=AREA, forecast_temp_code=TEMP_POINT)

    assert forecast.precip_prob_max == {NOV_16: 10}
    assert forecast.temp_min_c == {}
    assert forecast.temp_max_c == {NOV_16: 19.0}


@pytest.mark.parametrize(
    ("area_code", "temp_code", "missing"),
    [("130099", TEMP_POINT, "weatherCodes"), (AREA, "44999", "temps")],
)
def test_parse_forecast_reports_an_unknown_code(
    area_code: str, temp_code: str, missing: str
) -> None:
    with pytest.raises(
        WeatherFetchError, match=f"no {missing} for .*; set the weather place again"
    ) as error:
        parse_forecast(forecast_17h(), area_code=area_code, forecast_temp_code=temp_code)
    assert area_code not in str(error.value)
    assert temp_code not in str(error.value)


def _set(path: tuple[Any, ...], value: Any) -> Callable[[list[Any]], None]:
    def apply(payload: list[Any]) -> None:
        target: Any = payload
        for key in path[:-1]:
            target = target[key]
        target[path[-1]] = value

    return apply


@pytest.mark.parametrize(
    "broken",
    [
        lambda p: p.clear(),
        lambda p: p[0].pop("timeSeries"),
        _set((0, "reportDatetime"), "2026-11-15T17:00:00"),  # 時差がない
        _set((0, "timeSeries", 0, "areas", 0, "weatherCodes"), ["313", "111"]),  # 数が合わない
        _set((0, "timeSeries", 0, "areas", 0, "weatherCodes"), ["晴れ", "111", "212"]),
        _set((0, "timeSeries", 1, "areas", 0, "pops"), ["150", "0", "0", "0", "10"]),
        _set((0, "timeSeries", 2, "areas", 0, "temps"), [11, 19]),  # 文字列でない
    ],
)
def test_parse_forecast_rejects_unexpected_payload(broken: Callable[[list[Any]], None]) -> None:
    payload = forecast_17h()
    broken(payload)

    with pytest.raises(WeatherFetchError):
        parse_forecast(payload, area_code=AREA, forecast_temp_code=TEMP_POINT)


def test_parse_forecast_rejects_a_non_array() -> None:
    with pytest.raises(WeatherFetchError):
        parse_forecast({"timeSeries": []}, area_code=AREA, forecast_temp_code=TEMP_POINT)


# --- アメダス -------------------------------------------------------------------


def test_parse_latest_time() -> None:
    assert parse_latest_time("2026-11-15T18:50:00+09:00\n") == jst(15, 18, 50)


@pytest.mark.parametrize("text", ["", "2026-11-15T18:50:00", "<html>"])
def test_parse_latest_time_rejects_unexpected_text(text: str) -> None:
    with pytest.raises(WeatherFetchError):
        parse_latest_time(text)


@pytest.mark.parametrize(
    ("latest", "block"),
    [
        (jst(15, 18, 50), "20261115_18"),
        (jst(15, 0, 0), "20261115_00"),
        (jst(15, 23, 50), "20261115_21"),
        (dt.datetime(2026, 11, 15, 15, 0, tzinfo=dt.UTC), "20261116_00"),  # 日本時間で決める
    ],
)
def test_amedas_point_url(latest: dt.datetime, block: str) -> None:
    assert amedas_point_url(AMEDAS, latest) == (
        f"https://www.jma.go.jp/bosai/amedas/data/point/44132/{block}.json"
    )


def test_parse_amedas_point_uses_the_latest_observation() -> None:
    observation = parse_amedas_point(amedas_point(), latest=jst(15, 18, 50))

    assert observation == OutdoorReading(ts=jst(15, 18, 50), temperature_c=12.4, humidity_pct=94.0)


def test_parse_amedas_point_falls_back_when_the_latest_is_not_there_yet() -> None:
    payload = amedas_point()
    del payload["20261115185000"]

    observation = parse_amedas_point(payload, latest=jst(15, 18, 50))

    assert observation.ts == jst(15, 18, 40)


def test_parse_amedas_point_ignores_observations_after_latest() -> None:
    observation = parse_amedas_point(amedas_point(), latest=jst(15, 18, 40))

    assert observation.ts == jst(15, 18, 40)


@pytest.mark.parametrize(
    ("temp", "temperature_c"),
    [
        ([12.4, 0], 12.4),  # 正常
        ([12.4, 1], 12.4),  # 準正常（気象庁の画面でも表示する）
        ([12.4, 2], None),  # それ以外の品質の値は使わない
        ([12.4, 5], None),
        ([None, 0], None),
    ],
)
def test_parse_amedas_point_checks_quality(temp: list[Any], temperature_c: float | None) -> None:
    payload = {"20261115185000": {"temp": temp, "humidity": [94, 0]}}

    observation = parse_amedas_point(payload, latest=jst(15, 18, 50))

    assert observation.temperature_c == temperature_c


def test_parse_amedas_point_without_humidity_observation() -> None:
    payload = {"20261115185000": {"temp": [12.4, 0]}}

    observation = parse_amedas_point(payload, latest=jst(15, 18, 50))

    assert observation.humidity_pct is None


@pytest.mark.parametrize(
    "payload",
    [
        {},  # 観測がない
        {"20261115190000": {"temp": [12.4, 0]}},  # latest より後しかない
        {"2026-11-15 18:50": {"temp": [12.4, 0]}},  # 時刻の形が違う
        {"20261115185000": {"temp": [12.4]}},  # [値, 品質フラグ] でない
        {"20261115185000": {"temp": ["12.4", 0]}},  # 数でない
        {"20261115185000": [12.4, 0]},
        [],
    ],
)
def test_parse_amedas_point_rejects_unexpected_payload(payload: object) -> None:
    with pytest.raises(WeatherFetchError):
        parse_amedas_point(payload, latest=jst(15, 18, 50))


def test_parse_amedas_block_returns_every_observation_in_time_order() -> None:
    payload = amedas_point()
    payload = {key: payload[key] for key in reversed(list(payload))}  # 並び順に頼らない

    readings = parse_amedas_block(payload)

    assert readings == [
        OutdoorReading(ts=jst(15, 18, 30), temperature_c=12.3, humidity_pct=93.0),
        OutdoorReading(ts=jst(15, 18, 40), temperature_c=12.3, humidity_pct=94.0),
        OutdoorReading(ts=jst(15, 18, 50), temperature_c=12.4, humidity_pct=94.0),
    ]


def test_parse_amedas_block_keeps_observations_without_usable_values() -> None:
    # 使えない値の観測も、その時刻の行として返す（グラフでは空白になる）
    readings = parse_amedas_block({"20261115185000": {"temp": [12.4, 5]}})

    assert readings == [OutdoorReading(ts=jst(15, 18, 50), temperature_c=None, humidity_pct=None)]


@pytest.mark.parametrize(
    ("after", "before", "blocks"),
    [
        # 同じファイルの中の抜け
        (jst(15, 18, 30), jst(15, 19, 10), [jst(15, 18)]),
        # 前の観測がファイルの最後の時刻なら、そのファイルは読まない
        (jst(15, 17, 50), jst(15, 18, 30), [jst(15, 18)]),
        # 次の観測がファイルの最初の時刻なら、そのファイルは読まない
        (jst(15, 16, 0), jst(15, 18, 0), [jst(15, 15)]),
        # 日をまたぐ
        (jst(15, 20, 0), jst(16, 3, 30), [jst(15, 18), jst(15, 21), jst(16, 0), jst(16, 3)]),
        # 抜けていない（間が10分）
        (jst(15, 18, 30), jst(15, 18, 40), []),
    ],
)
def test_amedas_blocks_between(
    after: dt.datetime, before: dt.datetime, blocks: list[dt.datetime]
) -> None:
    assert amedas_blocks_between(after, before) == blocks


def test_amedas_blocks_between_uses_japan_time() -> None:
    after = dt.datetime(2026, 11, 15, 14, 50, tzinfo=dt.UTC)  # 日本時間 23:50
    before = dt.datetime(2026, 11, 15, 15, 20, tzinfo=dt.UTC)  # 日本時間 16日 0:20

    assert amedas_blocks_between(after, before) == [jst(16, 0)]


# --- 1回分の取得結果 --------------------------------------------------------------


def _forecast() -> JmaForecast:
    return parse_forecast(forecast_17h(), area_code=AREA, forecast_temp_code=TEMP_POINT)


def test_build_snapshot() -> None:
    fetched_at = dt.datetime(2026, 11, 15, 9, 52, tzinfo=dt.UTC)  # 日本時間 18:52
    observation = OutdoorReading(ts=jst(15, 18, 50), temperature_c=12.4, humidity_pct=94.0)

    snapshot = build_snapshot(_forecast(), observation, fetched_at=fetched_at)

    current = snapshot.current
    assert current.ts == jst(15, 18, 50)
    assert current.source is WeatherSource.JMA
    assert (current.temperature_c, current.humidity_pct) == (12.4, 94.0)
    assert current.weather_code == 313  # 観測した日（15日）の予報の天気
    assert current.fetched_at == fetched_at

    assert [d.date for d in snapshot.daily] == [NOV_15, NOV_16, NOV_17]
    today, tomorrow, day_after = snapshot.daily
    assert all(d.source is WeatherSource.JMA and d.fetched_at == fetched_at for d in snapshot.daily)
    assert (today.weather_code, today.precip_prob_max) == (313, 50)
    assert (today.temp_max_c, today.temp_min_c) == (None, None)  # 前に保存した値を残す（DB）
    assert (tomorrow.temp_max_c, tomorrow.temp_min_c) == (19.0, 11.0)
    assert (day_after.weather_code, day_after.precip_prob_max) == (212, None)


def test_build_snapshot_drops_past_days() -> None:
    # 0時を過ぎてから、前の日の 17時の発表を取得した
    fetched_at = dt.datetime(2026, 11, 15, 15, 5, tzinfo=dt.UTC)  # 日本時間 16日 0:05
    observation = OutdoorReading(ts=jst(16, 0, 0), temperature_c=11.8, humidity_pct=95.0)

    snapshot = build_snapshot(_forecast(), observation, fetched_at=fetched_at)

    assert [d.date for d in snapshot.daily] == [NOV_16, NOV_17]
    assert snapshot.current.weather_code == 111


# --- 通信 -----------------------------------------------------------------------


def _client(http: httpx.AsyncClient) -> JmaClient:
    return JmaClient(
        http,
        office_code="130000",
        area_code=AREA,
        forecast_temp_code=TEMP_POINT,
        amedas_code=AMEDAS,
    )


async def test_client_fetches_forecast_and_amedas() -> None:
    responses = {
        "https://www.jma.go.jp/bosai/forecast/data/forecast/130000.json": httpx.Response(
            200, json=forecast_17h()
        ),
        AMEDAS_LATEST_TIME_URL: httpx.Response(200, text="2026-11-15T18:50:00+09:00"),
        "https://www.jma.go.jp/bosai/amedas/data/point/44132/20261115_18.json": httpx.Response(
            200, json=amedas_point()
        ),
    }
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        requested.append(url)
        return responses[url]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        snapshot = await _client(http).fetch()

    assert sorted(requested) == sorted(responses)
    assert snapshot.current.ts == jst(15, 18, 50)
    assert snapshot.current.temperature_c == 12.4
    assert snapshot.current.source is WeatherSource.JMA


async def test_client_raises_on_http_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(httpx.HTTPStatusError):
            await _client(http).fetch()


async def test_client_raises_fetch_error_on_invalid_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>maintenance</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(WeatherFetchError, match="invalid JSON"):
            await _client(http).fetch()


def _point_url(block: str) -> str:
    return f"https://www.jma.go.jp/bosai/amedas/data/point/44132/{block}.json"


async def test_fetch_observations_reads_the_files_of_the_gap() -> None:
    responses = {
        _point_url("20261115_15"): httpx.Response(
            200,
            json={
                "20261115171000": {"temp": [13.0, 0], "humidity": [90, 0]},
                "20261115175000": {"temp": [12.8, 0], "humidity": [91, 0]},
            },
        ),
        _point_url("20261115_18"): httpx.Response(200, json=amedas_point()),
    }
    requested: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        requested.append(str(request.url))
        return responses[str(request.url)]

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        readings = await _client(http).fetch_observations(jst(15, 17, 10), jst(15, 18, 50))

    assert requested == [_point_url("20261115_15"), _point_url("20261115_18")]
    # 抜けの前後（17:10・18:50）は保存済みなので含めない
    assert [r.ts for r in readings] == [jst(15, 17, 50), jst(15, 18, 30), jst(15, 18, 40)]


async def test_fetch_observations_skips_files_that_are_no_longer_available(
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.INFO, logger="co2_monitor")

    def handler(request: httpx.Request) -> httpx.Response:
        if str(request.url) == _point_url("20261115_15"):
            return httpx.Response(404)
        return httpx.Response(200, json=amedas_point())

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        readings = await _client(http).fetch_observations(jst(15, 17, 0), jst(15, 19, 0))

    assert [r.ts for r in readings] == [jst(15, 18, 30), jst(15, 18, 40), jst(15, 18, 50)]
    assert "AMeDAS file from 2026-11-15T15:00:00+09:00 is not available (HTTP 404)" in caplog.text
    assert AMEDAS not in caplog.text


async def test_fetch_observations_raises_on_server_error() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(503)

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(httpx.HTTPStatusError):
            await _client(http).fetch_observations(jst(15, 17, 0), jst(15, 19, 0))


async def test_fetch_observations_raises_fetch_error_on_invalid_json() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text="<html>maintenance</html>")

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http:
        with pytest.raises(WeatherFetchError, match="invalid JSON"):
            await _client(http).fetch_observations(jst(15, 17, 0), jst(15, 19, 0))


async def test_client_describes_its_observations() -> None:
    async with httpx.AsyncClient() as http:
        client = _client(http)

    assert client.source is WeatherSource.JMA
    assert client.observation_interval == dt.timedelta(minutes=10)
