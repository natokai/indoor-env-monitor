"""ログの設定（NFR-0007：取り込みの結果・端末につながらなかったこと・取得失敗・範囲外の値をファイルに記録する）。"""

from __future__ import annotations

import logging
import sys
from logging.handlers import RotatingFileHandler
from pathlib import Path

from co2_monitor.config import LOG_DIR

LOG_FILE_NAME = "backend.log"
LOG_FORMAT = "%(asctime)s %(levelname)-8s %(name)s: %(message)s"
MAX_LOG_BYTES = 5 * 1024 * 1024
LOG_BACKUP_COUNT = 5


def configure_logging(
    log_dir: Path = LOG_DIR, level: int = logging.INFO, console_level: int = logging.NOTSET
) -> None:
    """ルートロガーにファイル（ローテーションあり）と標準エラーの出力先を設定する。

    console_level：標準エラーに出す、いちばん低いレベル。
    """
    log_dir.mkdir(parents=True, exist_ok=True)
    formatter = logging.Formatter(LOG_FORMAT)

    file_handler = RotatingFileHandler(
        log_dir / LOG_FILE_NAME,
        maxBytes=MAX_LOG_BYTES,
        backupCount=LOG_BACKUP_COUNT,
        encoding="utf-8",
    )
    file_handler.setFormatter(formatter)

    handlers: list[logging.Handler] = [file_handler]
    # pythonw.exe（タスクスケジューラから起動）では標準エラーがない
    if sys.stderr is not None:
        stream_handler = logging.StreamHandler()
        stream_handler.setFormatter(formatter)
        stream_handler.setLevel(console_level)
        handlers.append(stream_handler)

    logging.basicConfig(level=level, handlers=handlers, force=True)
    # 1分ごとのアクセスログでファイルが埋まらないようにする
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    # 問い合わせの URL（天気の地域の座標、地図のリンク）を残さない（NFR-0017）
    logging.getLogger("httpx").setLevel(logging.WARNING)
