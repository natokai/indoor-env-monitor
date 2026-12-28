"""DB のバックアップ（DSN-0034）。バックエンドが動いている間も実行できる。

    python -m co2_monitor.backup <書き出し先のフォルダ>

monitor-YYYYMMDD-HHMMSS.db という名前で書き出す。体調などの個人の記録を含むので、共有しない。
"""

from __future__ import annotations

import argparse
import datetime as dt
from pathlib import Path

from sqlalchemy import URL, create_engine
from sqlalchemy.exc import SQLAlchemyError

from co2_monitor.config import get_settings


def backup_database(source: Path, destination: Path, now: dt.datetime) -> Path:
    """source の DB を、destination のフォルダの1つのファイルに書き出す。書き出したファイルを返す。

    DB のファイルをそのままコピーすると、まだ本体に入っていない書き込み（-wal のファイル）が抜ける。
    """
    if not source.is_file():
        raise FileNotFoundError(f"database not found: {source}")
    file = destination / f"monitor-{now:%Y%m%d-%H%M%S}.db"
    if file.exists():
        raise FileExistsError(f"backup already exists: {file}")
    destination.mkdir(parents=True, exist_ok=True)
    engine = create_engine(URL.create("sqlite", database=str(source)))
    try:
        with engine.connect() as connection:
            connection.exec_driver_sql("VACUUM INTO ?", (str(file),))
    finally:
        engine.dispose()
    return file


def main() -> None:
    parser = argparse.ArgumentParser(description="DB を1つのファイルに書き出す")
    parser.add_argument("destination", type=Path, help="書き出し先のフォルダ")
    destination: Path = parser.parse_args().destination
    now = dt.datetime.now().astimezone()
    try:
        file = backup_database(get_settings().database_file, destination, now)
    except (OSError, SQLAlchemyError) as exc:
        raise SystemExit(str(exc)) from exc
    print(f"書き出しました: {file}")


if __name__ == "__main__":
    main()
