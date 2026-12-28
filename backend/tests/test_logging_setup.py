"""ログの設定（NFR-0007）のテスト。"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from pathlib import Path

import pytest

from co2_monitor.logging_setup import LOG_FILE_NAME, configure_logging


@pytest.fixture(autouse=True)
def restore_logging() -> Iterator[None]:
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    # 入れ替えで閉じられないように、テストの間だけ外しておく
    root.handlers.clear()
    yield
    for handler in root.handlers:
        handler.close()
    root.handlers[:] = handlers
    root.setLevel(level)


def test_the_requested_urls_are_not_logged(tmp_path: Path) -> None:
    # 天気の問い合わせの URL と地図のリンクから、住んでいる地域が分かる
    configure_logging(tmp_path)

    logging.getLogger("httpx").info("HTTP Request: GET https://maps.app.goo.gl/AbC123")
    logging.getLogger("co2_monitor").info("Backend started")

    log = (tmp_path / LOG_FILE_NAME).read_text(encoding="utf-8")
    assert "Backend started" in log
    assert "maps.app.goo.gl" not in log
