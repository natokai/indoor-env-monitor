"""起動の入り口：`python -m co2_monitor`（タスクスケジューラからもこれで起動する）。"""

from __future__ import annotations

import asyncio
import datetime as dt
import logging
import os
import socket

import uvicorn
from pydantic import ValidationError

from co2_monitor.app import create_app
from co2_monitor.config import (
    ENV_FILE,
    PROJECT_DIR,
    RELEASE_DIR,
    SERVER_HOST,
    Settings,
    get_settings,
)
from co2_monitor.logging_setup import configure_logging
from co2_monitor.release_record import write_run_record

logger = logging.getLogger(__name__)


def record_run() -> None:
    """起動記録を書く（FR-0084）。書けなくても起動は続ける（記録がなくても測定には困らない）。"""
    try:
        revision = write_run_record(RELEASE_DIR, PROJECT_DIR, os.getpid(), dt.datetime.now(dt.UTC))
    except OSError:
        logger.exception("Could not write the run record")
        return
    # commit が None なら、git を呼べなかった（タスクスケジューラから起動したときの PATH など）
    logger.info("Wrote the run record (commit: %s, dirty: %s)", revision.commit, revision.dirty)


class RecordingServer(uvicorn.Server):
    """待ち受けを始めたあとに起動記録を書くサーバー（FR-0084）。

    lifespan の起動処理は待ち受けの前に走るので、そこでは書かない（ポートが使われていて
    起動に失敗したときにも、動いているほうの記録を上書きしてしまうため）。
    待ち受けに失敗すると、uvicorn は startup() の中で終了する。
    """

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        # git の呼び出しで、起動直後の処理（天気の取得など）を止めない
        await asyncio.to_thread(record_run)


def load_settings() -> Settings:
    """設定を読む。誤りがあれば、ログに残して終わる。"""
    try:
        return get_settings()
    except ValidationError as exc:
        # 画面なしで起動したときも、設定の誤りをログで確かめられるようにする（値は出さない）
        logger.error("Invalid settings in %s: %s", ENV_FILE.name, exc)
        raise SystemExit(1) from exc


def server_config(settings: Settings) -> uvicorn.Config:
    return uvicorn.Config(
        create_app(),
        host=SERVER_HOST,
        port=settings.server_port,
        log_config=None,  # configure_logging() の設定を使う
    )


def main() -> None:
    configure_logging()
    settings = load_settings()
    config = server_config(settings)
    server = RecordingServer(config) if settings.release_record else uvicorn.Server(config)
    asyncio.run(server.serve())


if __name__ == "__main__":
    main()
