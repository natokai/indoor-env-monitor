"""テストで共有する準備。DB は一時フォルダに作る本物の SQLite を使う。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from co2_monitor.database import Database, open_database


@pytest.fixture
async def database(tmp_path: Path) -> AsyncIterator[Database]:
    async with open_database(tmp_path / "monitor.db") as database:
        yield database
