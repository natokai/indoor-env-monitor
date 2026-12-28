"""設定（DSN-0021 の .env）と、変更しない固定値。"""

from __future__ import annotations

import base64
import binascii
import datetime as dt
import os
from functools import cached_property, lru_cache
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# --- パス -------------------------------------------------------------------
# backend/ ディレクトリ（src/co2_monitor/config.py から2つ上）
BACKEND_DIR: Final = Path(__file__).resolve().parents[2]
PROJECT_DIR: Final = BACKEND_DIR.parent
# 配布用のフォルダ（DSN-0133）にだけ置く印（scripts/build_release.py が作る）
BUNDLE_MARKER: Final = PROJECT_DIR / "bundle.json"


def data_root(*, bundled: bool) -> Path:
    """記録（DB）・ログ・`.env` を置くフォルダ。

    配布用のフォルダでは、新しい版に入れ替えても記録が消えないように、ユーザーごとの場所に置く。
    """
    if not bundled:
        return BACKEND_DIR
    local = os.environ.get("LOCALAPPDATA")
    return (Path(local) if local else Path.home() / "AppData" / "Local") / "co2-monitor"


DATA_ROOT: Final = data_root(bundled=BUNDLE_MARKER.is_file())
ENV_FILE: Final = DATA_ROOT / ".env"
DEFAULT_DATABASE_FILE: Final = DATA_ROOT / "data" / "monitor.db"
LOG_DIR: Final = DATA_ROOT / "logs"
FRONTEND_DIST_DIR: Final = PROJECT_DIR / "frontend" / "dist"
# 起動記録とビルド記録（FR-0084）の書き出し先
RELEASE_DIR: Final = PROJECT_DIR / ".release"

# --- サーバー（DSN-0003 / NFR-0009：自分のPCからのみ） ------------------------------
SERVER_HOST: Final = "127.0.0.1"
# 受け付ける要求の Host と Origin のホスト名（別のサイトからの操作と読み出しを断る。DSN-0120）
ALLOWED_HOSTNAMES: Final = frozenset({"localhost", "127.0.0.1"})

# --- 端末（DSN-0012 / FR-0019） ------------------------------------------------------
# 以下の名前は firmware/co2-monitor-base.yaml と同じにする
DEVICE_NAME: Final = "co2-monitor"  # esphome.name（つないだ相手の名前を確かめる）
DEVICE_READ_ACTION: Final = "read_records"  # api.actions の記録の読み出し
DEVICE_API_PORT: Final = 6053
DEVICE_API_KEY_BYTES: Final = 32
# 端末につながる（名前を調べ、暗号化を始める）までに待つ時間
DEVICE_CONNECT_TIMEOUT_S: Final = 15.0
# 1回の読み出しの応答を待つ時間
DEVICE_REQUEST_TIMEOUT_S: Final = 10.0
# 1回の読み出しで頼む記録の数（record_log.cpp の MAX_RECORDS_PER_RESPONSE と同じ値）。
# ESPHome は応答の JSON を 5,120 バイトで切り詰めるので、最長の記録（53 文字）でも収まる数にする
DEVICE_READ_BATCH: Final = 64
# 端末の記録1件が表す時間[分]（SCD41 の update_interval 60s ごとに1件。FR-0014）
RECORD_INTERVAL_MIN: Final = 1

# --- 日ごとの集計（DSN-0031） -------------------------------------------------------
# 起動時の集計表の作り直しに失敗したとき（DB が使用中など）、やり直すまでの間隔
DAILY_STATS_RETRY_S: Final = 60.0

# --- 体調の引き継ぎ（FR-0041）と空欄の埋め（FR-0042） -----------------------------------
# 記録のない日・空欄を埋められなかったとき（DB が使用中など）、やり直すまでの間隔
CONDITION_CARRY_RETRY_S: Final = 60.0

# --- 外部API（DSN-0070） ------------------------------------------------------------
# 天気の取得元への1回の問い合わせを待つ時間（どちらの取得元でも同じ）
WEATHER_HTTP_TIMEOUT_S: Final = 10.0
# 止まっていた間の観測をさかのぼって埋める範囲（FR-0030。気象庁に残っていない分は埋まらない）
WEATHER_BACKFILL_DAYS: Final = 7


class Settings(BaseSettings):
    """`.env`（または環境変数）から読む設定。"""

    model_config = SettingsConfigDict(
        env_file=ENV_FILE,
        env_file_encoding="utf-8",
        extra="ignore",
        # 空の値（例：`CONDITION_AUTO_FILL_SINCE=`）は書いていないのと同じにする
        env_ignore_empty=True,
        frozen=True,
        # 検証エラーに入力値（端末の鍵など）を出さない（NFR-0017）
        hide_input_in_errors=True,
    )

    # DB のファイル。相対パスは DATA_ROOT（ふつうは backend/）から数える
    # （起動したときのフォルダで変わらないように）
    database_file: Path = DEFAULT_DATABASE_FILE
    # 端末の住所（mDNS の名前か IP アドレス）
    device_host: str = Field(default="co2-monitor.local", min_length=1)
    # 端末の API の鍵。自分でビルドした端末を使うときだけ書く（firmware/secrets.yaml の
    # api_encryption_key と同じ値）。書かなければ、画面の「端末の準備」で作る（FR-0009）
    device_api_key: SecretStr | None = None
    weather_interval_min: int = Field(default=10, ge=1)
    tz_display: str = "Asia/Tokyo"
    # 画面と API のポート（DSN-0003）
    server_port: int = Field(default=8000, ge=1, le=65535)
    # 体調の自動の記録（FR-0041・FR-0042）を始める日。書かなければ自動では記録しない
    condition_auto_fill_since: dt.date | None = None
    # 起動記録（FR-0084）を書くか
    release_record: bool = False

    @field_validator("database_file")
    @classmethod
    def _resolve_database_file(cls, value: Path) -> Path:
        return DATA_ROOT / value

    @field_validator("device_api_key")
    @classmethod
    def _validate_api_key(cls, value: SecretStr | None) -> SecretStr | None:
        if value is None:
            return None
        # ESPHome の鍵は 32 バイトを base64 にしたもの
        try:
            decoded = base64.b64decode(value.get_secret_value(), validate=True)
        except binascii.Error as exc:
            raise ValueError("DEVICE_API_KEY must be base64") from exc
        if len(decoded) != DEVICE_API_KEY_BYTES:
            raise ValueError(f"DEVICE_API_KEY must decode to {DEVICE_API_KEY_BYTES} bytes")
        return value

    @field_validator("tz_display")
    @classmethod
    def _validate_time_zone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ZoneInfoNotFoundError, ValueError) as exc:
            raise ValueError(f"unknown time zone: {value!r}") from exc
        return value

    @cached_property
    def display_zone(self) -> ZoneInfo:
        return ZoneInfo(self.tz_display)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
