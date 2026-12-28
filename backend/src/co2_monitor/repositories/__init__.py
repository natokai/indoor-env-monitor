"""DBへの読み書き（テーブルごとに1クラス。端末の記録の取り込みだけは複数のテーブルをまとめて扱う）。"""

from co2_monitor.repositories.comfort_ranges import ComfortRangesRepository
from co2_monitor.repositories.conditions import ConditionRepository
from co2_monitor.repositories.device_import import DeviceImportRepository
from co2_monitor.repositories.device_key import DeviceKeyRepository
from co2_monitor.repositories.import_interval import ImportIntervalRepository
from co2_monitor.repositories.indoor import IndoorReadingRepository
from co2_monitor.repositories.indoor_correction import IndoorCorrectionRepository
from co2_monitor.repositories.indoor_daily_stats import DailyStatsRepository
from co2_monitor.repositories.weather import WeatherRepository

__all__ = [
    "ComfortRangesRepository",
    "ConditionRepository",
    "DailyStatsRepository",
    "DeviceImportRepository",
    "DeviceKeyRepository",
    "ImportIntervalRepository",
    "IndoorCorrectionRepository",
    "IndoorReadingRepository",
    "WeatherRepository",
]
