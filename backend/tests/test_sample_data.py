"""見本モードの値（DSN-0112 / FR-0070）のテスト。"""

from __future__ import annotations

import datetime as dt
from zoneinfo import ZoneInfo

import pytest

from co2_monitor.models import VALID_RANGES, IndoorReading, Metric
from co2_monitor.services import sample_data

JST = ZoneInfo("Asia/Tokyo")
NOW = dt.datetime(2026, 11, 3, 3, 4, 30, tzinfo=dt.UTC)
MINUTE = dt.timedelta(minutes=1)


def readings(start: dt.datetime, days: float) -> list[IndoorReading]:
    return sample_data.indoor_readings(start, start + dt.timedelta(days=days), JST)


def test_continuing_later_gives_the_same_values() -> None:
    middle = NOW + dt.timedelta(minutes=7, seconds=13)
    end = NOW + dt.timedelta(minutes=30)
    whole = sample_data.indoor_readings(NOW, end, JST)

    first = sample_data.indoor_readings(NOW, middle, JST)
    rest = sample_data.indoor_readings(middle, end, JST)

    assert first + rest == whole
    assert [r.ts for r in whole[:2]] == [
        NOW.replace(minute=5, second=0),
        NOW.replace(minute=6, second=0),
    ]
    assert whole[-1].ts <= end


@pytest.mark.parametrize("month", [1, 4, 7, 10])
def test_values_look_like_a_room_in_every_season(month: int) -> None:
    rows = readings(dt.datetime(2026, month, 5, tzinfo=dt.UTC), 14)

    limits = {
        Metric.CO2: (380, 1400),
        Metric.TEMPERATURE: (16, 29),
        Metric.HUMIDITY: (30, 75),
    }
    for metric, (low, high) in limits.items():
        values = [getattr(row, metric.value) for row in rows]
        assert low <= min(values) and max(values) <= high, metric
        assert VALID_RANGES[metric].contains(min(values))
    # 換気が要る時間も、要らない時間もある
    co2 = [row.co2_ppm or 0 for row in rows]
    assert min(co2) < 500 and max(co2) > 1000


def test_values_do_not_jump_at_midnight() -> None:
    midnight = dt.datetime(2026, 11, 3, 15, 0, tzinfo=dt.UTC)
    for n in range(30):
        moment = midnight + n * dt.timedelta(days=1)
        before = sample_data.indoor_reading(moment - MINUTE, JST)
        after = sample_data.indoor_reading(moment, JST)
        assert abs((before.co2_ppm or 0) - (after.co2_ppm or 0)) < 25
        assert abs((before.temperature_c or 0) - (after.temperature_c or 0)) <= 0.3


def test_the_forecast_agrees_with_the_observations() -> None:
    day = dt.date(2026, 11, 3)
    start = dt.datetime(2026, 11, 2, 14, 59, tzinfo=dt.UTC)
    observed = sample_data.weather_observations(start, start + dt.timedelta(days=1), JST)
    forecast = sample_data.daily_forecast(day, NOW)

    assert {row.weather_code for row in observed} == {forecast.weather_code}
    temperatures = [row.temperature_c or 0 for row in observed]
    assert forecast.temp_max_c == pytest.approx(max(temperatures), abs=1)
    assert forecast.temp_min_c == pytest.approx(min(temperatures), abs=1)


def test_some_days_have_no_condition() -> None:
    days = [dt.date(2026, 7, 1) + dt.timedelta(days=n) for n in range(120)]
    entries = [sample_data.condition_entry(day) for day in days]

    assert 5 < entries.count(None) < 30
    levels = {entry.condition for entry in entries if entry}
    assert levels == {"good", "normal", "bad"}
