"""設定（DSN-0021 の .env）の検証のテスト。"""

from __future__ import annotations

import base64
from pathlib import Path

import pytest

from co2_monitor.config import BACKEND_DIR, Settings, data_root
from tests.factories import TEST_API_KEY, make_settings


@pytest.mark.parametrize("key", ["not base64!", base64.b64encode(b"short").decode()])
def test_settings_reject_a_bad_device_api_key(key: str) -> None:
    with pytest.raises(ValueError, match="DEVICE_API_KEY") as excinfo:
        make_settings(device_api_key=key)
    assert key not in str(excinfo.value)  # 鍵の値はエラーにも出さない


def test_empty_values_in_env_mean_not_set(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DEVICE_API_KEY", TEST_API_KEY)
    monkeypatch.setenv("CONDITION_AUTO_FILL_SINCE", "")

    assert Settings(_env_file=None).condition_auto_fill_since is None


def test_the_device_key_is_optional() -> None:
    assert make_settings(device_api_key=None).device_api_key is None


def test_database_file_defaults_to_the_ignored_data_folder() -> None:
    assert make_settings().database_file == BACKEND_DIR / "data" / "monitor.db"


def test_database_file_is_relative_to_the_backend_folder(tmp_path: Path) -> None:
    # 起動したときのフォルダで、使う DB が変わらないようにする
    assert make_settings(database_file="other/my.db").database_file == BACKEND_DIR / "other/my.db"
    assert make_settings(database_file=tmp_path / "my.db").database_file == tmp_path / "my.db"


def test_a_bundled_app_keeps_its_data_outside_its_own_folder(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))

    assert data_root(bundled=False) == BACKEND_DIR
    assert data_root(bundled=True) == tmp_path / "co2-monitor"


def test_optional_features_are_off_by_default() -> None:
    settings = make_settings()

    assert settings.server_port == 8000
    assert settings.weather_interval_min == 10
    assert settings.condition_auto_fill_since is None
    assert settings.release_record is False
