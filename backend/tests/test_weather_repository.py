"""外の天気の保存と集計（FR-0027 / DSN-0070）のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import dataclasses
import datetime as dt

import pytest

from co2_monitor.database import Database
from co2_monitor.models import (
    Bucket,
    OutdoorReading,
    WeatherCurrent,
    WeatherDaily,
    WeatherPlace,
    WeatherSnapshot,
    WeatherSource,
)
from co2_monitor.repositories import WeatherRepository
from tests.factories import TOKYO_JMA, TOKYO_POINT

JST = dt.timezone(dt.timedelta(hours=9))
TEN_MINUTES = dt.timedelta(minutes=10)
JMA, OPEN_METEO = WeatherSource.JMA, WeatherSource.OPEN_METEO
TODAY = dt.date(2026, 11, 3)


def jst(day: int, hour: int = 0, minute: int = 0) -> dt.datetime:
    return dt.datetime(2026, 11, day, hour, minute, tzinfo=JST)


def current(ts: dt.datetime, temperature: float | None = 10.0) -> WeatherCurrent:
    return WeatherCurrent(ts, JMA, temperature, 60.0, 101, fetched_at=ts)


MORNING = WeatherDaily(TODAY, JMA, 14.0, 5.0, 101, 10, fetched_at=jst(3, 5))


@pytest.fixture
def weather(database: Database) -> WeatherRepository:
    return WeatherRepository(database)


async def save(weather: WeatherRepository, now: WeatherCurrent, *daily: WeatherDaily) -> None:
    await weather.save_snapshot(WeatherSnapshot(now, daily))


async def test_nothing_is_stored_at_first(weather: WeatherRepository) -> None:
    assert await weather.get_latest_current() is None
    assert await weather.get_daily(TODAY) is None
    assert await weather.list_series(jst(1), jst(5), Bucket.RAW, "Asia/Tokyo") == []
    assert await weather.list_series(jst(1), jst(5), Bucket.DAY, "Asia/Tokyo") == []


async def test_the_same_observation_is_replaced(weather: WeatherRepository) -> None:
    await save(weather, current(jst(3, 9)))
    replaced = WeatherCurrent(jst(3, 9), OPEN_METEO, None, 55.0, 3, fetched_at=jst(3, 10))
    await save(weather, current(jst(3, 8)))
    await save(weather, replaced)

    assert await weather.get_latest_current() == replaced


async def test_values_missing_from_a_new_forecast_are_kept(weather: WeatherRepository) -> None:
    await save(weather, current(jst(3, 5)), MORNING)
    evening = WeatherDaily(TODAY, JMA, None, None, 200, None, fetched_at=jst(3, 17))
    await save(weather, current(jst(3, 17)), evening)

    assert await weather.get_daily(TODAY) == dataclasses.replace(
        MORNING, weather_code=200, fetched_at=jst(3, 17)
    )


async def test_another_source_replaces_the_whole_forecast(weather: WeatherRepository) -> None:
    await save(weather, current(jst(3, 5)), MORNING)
    other = WeatherDaily(TODAY, OPEN_METEO, 13.0, None, None, None, fetched_at=jst(3, 6))
    await save(weather, current(jst(3, 6)), other)

    assert await weather.get_daily(TODAY) == other


async def test_every_forecast_day_is_saved(weather: WeatherRepository) -> None:
    tomorrow = dataclasses.replace(MORNING, date=TODAY + dt.timedelta(days=1), temp_max_c=9.0)
    await save(weather, current(jst(3, 5)), MORNING, tomorrow)

    assert await weather.get_daily(TODAY) == MORNING
    assert await weather.get_daily(tomorrow.date) == tomorrow


async def test_added_observations_do_not_replace_existing_ones(weather: WeatherRepository) -> None:
    await save(weather, current(jst(3, 9)))
    added = await weather.add_observations(
        JMA,
        [OutdoorReading(jst(3, 9), 99.0, 99.0), OutdoorReading(jst(3, 9, 10), 9.5, None)],
        jst(4),
    )

    assert added == 1
    assert await weather.add_observations(JMA, [], jst(4)) == 0
    assert await weather.list_series(jst(3), jst(4), Bucket.RAW, "Asia/Tokyo") == [
        OutdoorReading(jst(3, 9), 10.0, 60.0),
        OutdoorReading(jst(3, 9, 10), 9.5, None),
    ]
    # その時刻に出ていた予報は分からないので、天気コードは空にする
    assert await weather.get_latest_current() == WeatherCurrent(
        jst(3, 9, 10), JMA, 9.5, None, None, fetched_at=jst(4)
    )


async def test_gaps_are_found_between_observations(weather: WeatherRepository) -> None:
    for hour, minute in [(9, 0), (9, 10), (9, 40), (10, 0), (10, 10)]:
        await save(weather, current(jst(3, hour, minute)))

    # 始まりには観測がある扱い。終わりより後の観測は見ない
    assert await weather.list_observation_gaps(jst(3, 8, 30), jst(3, 10), TEN_MINUTES) == [
        (jst(3, 8, 30), jst(3, 9)),
        (jst(3, 9, 10), jst(3, 9, 40)),
        (jst(3, 9, 40), jst(3, 10)),
    ]
    assert await weather.list_observation_gaps(jst(3, 10), jst(3, 10, 10), TEN_MINUTES) == []


@pytest.mark.parametrize(
    ("bucket", "expected"),
    [
        (
            Bucket.HOUR,
            [
                OutdoorReading(jst(2, 23), 8.0, 60.0),
                OutdoorReading(jst(3, 0), 9.3, 60.0),  # 9.25 を四捨五入
                OutdoorReading(jst(3, 5), None, 60.0),
            ],
        ),
        (
            Bucket.DAY,
            [OutdoorReading(jst(2), 8.0, 60.0), OutdoorReading(jst(3), 9.3, 60.0)],
        ),
    ],
)
async def test_averages_by_bucket(
    weather: WeatherRepository, bucket: Bucket, expected: list[OutdoorReading]
) -> None:
    await save(weather, current(jst(2, 23, 50), 8.0))
    await save(weather, current(jst(3, 0, 0), 9.2))
    await save(weather, current(jst(3, 0, 10), 9.3))
    await save(weather, current(jst(3, 5, 0), None))

    assert await weather.list_series(jst(2), jst(4), bucket, "Asia/Tokyo") == expected


# --- 天気の地域と取得元（FR-0031） ----------------------------------------------------


async def test_no_place_is_stored_at_first(weather: WeatherRepository) -> None:
    assert await weather.get_place() is None


async def test_the_latest_place_is_kept(weather: WeatherRepository) -> None:
    snapshot = WeatherSnapshot(current(jst(3, 9)), ())
    link = "https://maps.app.goo.gl/AbC123"
    for place in [
        WeatherPlace(TOKYO_POINT, TOKYO_JMA, link, "東京都千代田区"),
        WeatherPlace(TOKYO_POINT, None, link, None),
        WeatherPlace(TOKYO_POINT, None),
    ]:
        await weather.replace_place(place, snapshot, TODAY)
        assert await weather.get_place() == place


async def test_weather_of_the_previous_place_is_not_shown_as_the_new_one(
    weather: WeatherRepository,
) -> None:
    yesterday = dataclasses.replace(MORNING, date=TODAY - dt.timedelta(days=1))
    tomorrow = dataclasses.replace(MORNING, date=TODAY + dt.timedelta(days=1))
    await save(weather, current(jst(3, 8, 50)), yesterday, MORNING, tomorrow)
    await save(weather, current(jst(3, 9, 10)))
    # 新しい地域の観測は、前の地域の最新より少し古いことがある
    observed = current(jst(3, 9), 5.0)
    evening = WeatherDaily(TODAY, JMA, None, None, 200, None, fetched_at=jst(3, 17))

    await weather.replace_place(
        WeatherPlace(TOKYO_POINT, TOKYO_JMA), WeatherSnapshot(observed, (evening,)), TODAY
    )

    assert await weather.get_latest_current() == observed
    # 同じ取得元でも、前の地域の最高・最低気温を引き継がない
    assert await weather.get_daily(TODAY) == evening
    assert await weather.get_daily(tomorrow.date) is None
    # 過ぎた日と、それまでの観測は残す
    assert await weather.get_daily(yesterday.date) == yesterday
    assert len(await weather.list_series(jst(3), jst(4), Bucket.RAW, "Asia/Tokyo")) == 2
