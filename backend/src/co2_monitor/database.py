"""SQLite への接続（DSN-0024）。"""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Final

from sqlalchemy import URL, Connection, event, inspect
from sqlalchemy.engine.interfaces import DBAPIConnection
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine
from sqlalchemy.pool import ConnectionPoolEntry
from sqlalchemy.schema import CreateColumn

from co2_monitor.schema import metadata

POOL_SIZE: Final = 4
# 空いている接続と、ほかの書き込みの終わりを待つ時間の上限
WAIT_TIMEOUT_S: Final = 10.0

# 書き込むための接続に付ける印
_WRITE_OPTION: Final = "co2_monitor_write"


def _prepare_connection(connection: DBAPIConnection, _entry: ConnectionPoolEntry) -> None:
    # トランザクションの始め方は _begin で決めるので、sqlite3 に自動で始めさせない
    connection.isolation_level = None
    cursor = connection.cursor()
    # 書き込みの間も読めるようにする（取り込みの間も画面の表示を止めない）
    cursor.execute("PRAGMA journal_mode = WAL")
    cursor.close()


def _begin(connection: Connection) -> None:
    """書き込みは、読む前から順番を待つ。読んでから書くまでの間に、ほかの書き込みを挟ませない。"""
    writes = connection.get_execution_options().get(_WRITE_OPTION, False)
    connection.exec_driver_sql("BEGIN IMMEDIATE" if writes else "BEGIN")


def _add_missing_columns(connection: Connection) -> None:
    """前の版で作った表に、あとから足した列を加える（すでにある行では空になる）。"""
    inspector = inspect(connection)
    for table in metadata.sorted_tables:
        existing = {column["name"] for column in inspector.get_columns(table.name)}
        for column in table.columns:
            if column.name not in existing:
                definition = CreateColumn(column).compile(dialect=connection.dialect)
                connection.exec_driver_sql(f"ALTER TABLE {table.name} ADD COLUMN {definition}")


class Database:
    """1つの SQLite ファイル。失敗はすべて sqlalchemy.exc.SQLAlchemyError になる。"""

    def __init__(self, file: Path) -> None:
        self._file = file
        self._engine = create_async_engine(
            URL.create("sqlite+aiosqlite", database=str(file)),
            pool_size=POOL_SIZE,
            max_overflow=0,
            pool_timeout=WAIT_TIMEOUT_S,
            connect_args={"timeout": WAIT_TIMEOUT_S},
            # エラーはログに出るので、体調の記録などの中身を含めない（NFR-0017）
            hide_parameters=True,
        )
        event.listen(self._engine.sync_engine, "connect", _prepare_connection)
        event.listen(self._engine.sync_engine, "begin", _begin)
        self._writer = self._engine.execution_options(**{_WRITE_OPTION: True})

    async def create_tables(self) -> None:
        """ファイルと、まだない表・列を作る。すでにあるデータは変えない。"""
        self._file.parent.mkdir(parents=True, exist_ok=True)
        async with self.write() as connection:
            await connection.run_sync(metadata.create_all)
            await connection.run_sync(_add_missing_columns)

    @asynccontextmanager
    async def read(self) -> AsyncIterator[AsyncConnection]:
        """読み出し。抜けるまで、始めたときの状態を読む。"""
        async with self._engine.connect() as connection:
            yield connection

    @asynccontextmanager
    async def write(self) -> AsyncIterator[AsyncConnection]:
        """1つのトランザクション。例外で抜けたら、何も保存しない。"""
        async with self._writer.begin() as connection:
            yield connection

    async def close(self) -> None:
        await self._engine.dispose()


@asynccontextmanager
async def open_database(file: Path) -> AsyncIterator[Database]:
    """使える状態（表がそろった状態）の DB を開き、抜けるときに閉じる。"""
    database = Database(file)
    try:
        await database.create_tables()
        yield database
    finally:
        await database.close()
