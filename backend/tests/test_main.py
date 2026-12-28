"""起動の入り口（__main__）：待ち受けを始めたあとに起動記録を書くこと（FR-0084）のテスト。

記録の出力先は一時フォルダに差し替え、リポジトリの .release には書かない。
既定のポート（8000）は使わず、DB を使わない空のアプリを空いているポートで起動する。
"""

from __future__ import annotations

import asyncio
import json
import logging
import os
import socket
from pathlib import Path

import pytest
import uvicorn
from fastapi import FastAPI

from co2_monitor import __main__ as entry
from co2_monitor.release_record import RUN_RECORD_FILE


@pytest.fixture
def release_dir(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / ".release"
    monkeypatch.setattr(entry, "RELEASE_DIR", path)
    return path


class OneShotServer(entry.RecordingServer):
    """起動の処理（記録の書き込みまで）が終わったら、すぐに止まるサーバー。"""

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self.should_exit = True


def serve_until_started(port: int) -> OneShotServer:
    """起動して、すぐに止める。起動に失敗したときの SystemExit は、そのまま出る。"""
    config = uvicorn.Config(FastAPI(), host="127.0.0.1", port=port, log_config=None)
    server = OneShotServer(config)
    asyncio.run(server.serve())
    return server


def test_writes_its_own_record_after_listening(release_dir: Path) -> None:
    server = serve_until_started(0)

    assert server.started
    record = json.loads((release_dir / RUN_RECORD_FILE).read_text(encoding="utf-8"))
    assert record["pid"] == os.getpid()


def test_does_not_write_when_the_port_is_in_use(release_dir: Path) -> None:
    # 動いているときにもう1つ起動した場合。動いているほうの記録を上書きしない
    with socket.socket() as occupied:
        occupied.bind(("127.0.0.1", 0))
        occupied.listen()
        with pytest.raises(SystemExit):
            serve_until_started(occupied.getsockname()[1])

    assert not release_dir.exists()


def test_keeps_running_when_the_record_cannot_be_written(
    release_dir: Path, caplog: pytest.LogCaptureFixture
) -> None:
    release_dir.write_text("", encoding="utf-8")  # フォルダを作れない

    with caplog.at_level(logging.ERROR, logger=entry.__name__):
        server = serve_until_started(0)

    assert server.started
    assert "Could not write the run record" in caplog.text
