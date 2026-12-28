"""DB のバックアップ（DSN-0034）のテスト。"""

from __future__ import annotations

import datetime as dt
import sys
from pathlib import Path

import pytest
from sqlalchemy import insert
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor import backup
from co2_monitor.backup import backup_database
from co2_monitor.database import Database
from co2_monitor.models import ConditionEntry, ConditionLevel
from co2_monitor.repositories import ConditionRepository
from co2_monitor.schema import device_import_state
from tests.factories import make_settings

NOW = dt.datetime(2026, 11, 3, 9, 5, 7)
ENTRY = ConditionEntry(dt.date(2026, 11, 3), ConditionLevel.GOOD, 36.5, 7.0, "メモ")


async def test_the_copy_has_what_was_saved_even_while_writing(
    database: Database, tmp_path: Path
) -> None:
    await ConditionRepository(database).upsert(ENTRY)

    async with database.write() as conn:  # バックエンドが動いている間に実行する
        await conn.execute(
            insert(device_import_state).values(log_uid=1, next_id=1, updated_at=NOW.astimezone())
        )
        file = backup_database(tmp_path / "monitor.db", tmp_path / "new" / "backup", NOW)

    assert file == tmp_path / "new" / "backup" / "monitor-20261103-090507.db"
    assert list(file.parent.iterdir()) == [file]  # この1つだけで戻せる
    copy = Database(file)
    assert [r.entry for r in await ConditionRepository(copy).list_until(NOW.date())] == [ENTRY]
    await copy.close()


def test_a_missing_database_is_an_error(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        backup_database(tmp_path / "monitor.db", tmp_path / "backup", NOW)

    assert list(tmp_path.iterdir()) == []  # 空の DB もフォルダも作らない


async def test_an_existing_backup_is_not_replaced(database: Database, tmp_path: Path) -> None:
    file = backup_database(tmp_path / "monitor.db", tmp_path, NOW)
    before = file.read_bytes()
    await ConditionRepository(database).upsert(ENTRY)

    with pytest.raises(FileExistsError):
        backup_database(tmp_path / "monitor.db", tmp_path, NOW)

    assert file.read_bytes() == before


def test_a_failed_backup_leaves_no_file(tmp_path: Path) -> None:
    source = tmp_path / "monitor.db"
    source.write_text("これは DB ではない" * 100, encoding="utf-8")

    with pytest.raises(SQLAlchemyError):
        backup_database(source, tmp_path / "backup", NOW)

    assert list((tmp_path / "backup").iterdir()) == []


async def test_the_command_uses_the_configured_database(
    database: Database,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    settings = make_settings(database_file=tmp_path / "monitor.db")
    monkeypatch.setattr(backup, "get_settings", lambda: settings)
    monkeypatch.setattr(sys, "argv", ["backup", str(tmp_path / "backup")])

    backup.main()

    [file] = (tmp_path / "backup").iterdir()
    assert str(file) in capsys.readouterr().out


def test_the_command_fails_without_a_database(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = make_settings(database_file=tmp_path / "monitor.db")
    monkeypatch.setattr(backup, "get_settings", lambda: settings)
    monkeypatch.setattr(sys, "argv", ["backup", str(tmp_path / "backup")])

    with pytest.raises(SystemExit, match=r"monitor\.db"):
        backup.main()
