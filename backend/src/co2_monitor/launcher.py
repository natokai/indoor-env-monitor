"""配布用のフォルダの「起動」（DSN-0134）：バックエンドを動かし、ブラウザで画面を開く。

    python -m co2_monitor.launcher

動いている間は黒い画面（コンソール）を出したままにし、閉じると終わる。
すでに動いていれば（ログオン時の自動起動など）、画面を開くだけにする。
"""

from __future__ import annotations

import asyncio
import logging
import os
import socket
import webbrowser

import httpx
import uvicorn

from co2_monitor.__main__ import load_settings, server_config
from co2_monitor.config import LOG_DIR, SERVER_HOST
from co2_monitor.logging_setup import configure_logging

STATE_TIMEOUT_S = 5.0


def read_device_paired(port: int) -> bool | None:
    """動いているバックエンドの、端末の準備が済んでいるか。このアプリが動いていなければ None。"""
    try:
        response = httpx.get(
            f"http://{SERVER_HOST}:{port}/api/settings", timeout=STATE_TIMEOUT_S, trust_env=False
        )
        paired = response.json()["device_paired"]
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        return None
    return paired if isinstance(paired, bool) else None


def is_port_in_use(port: int) -> bool:
    with socket.socket() as probe:
        probe.settimeout(1.0)
        return probe.connect_ex((SERVER_HOST, port)) == 0


def open_page(url: str, *, device_paired: bool) -> None:
    """画面を開く。端末の準備がまだなら、準備に使える Edge で開く（DSN-0049）。"""
    if not device_paired:
        try:
            os.startfile(f"microsoft-edge:{url}")
            return
        except OSError:
            pass  # Edge がなければ、ふだんのブラウザで開く（画面が、使えるブラウザを案内する）
    webbrowser.open(url)


class LauncherServer(uvicorn.Server):
    """待ち受けを始めたら、画面を開くサーバー。"""

    def __init__(self, config: uvicorn.Config, url: str) -> None:
        super().__init__(config)
        self._url = url
        self._opening: asyncio.Task[None] | None = None

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        # 自分への問い合わせに答えられるように、起動の処理が終わってから開く
        self._opening = asyncio.create_task(asyncio.to_thread(self._open))

    def _open(self) -> None:
        paired = read_device_paired(self.config.port)
        open_page(self._url, device_paired=paired is not False)


def main() -> None:
    configure_logging(console_level=logging.ERROR)
    settings = load_settings()
    port = settings.server_port
    url = f"http://localhost:{port}/"

    paired = read_device_paired(port)
    if paired is not None:
        print("すでに動いています。画面を開きます。")
        open_page(url, device_paired=paired)
        return
    if is_port_in_use(port):
        print(f"ほかのアプリがポート {port} を使っているため、起動できません。")
        print("「はじめに」の「困ったとき」を見てください。")
        raise SystemExit(1)

    print("室内環境モニターを動かしています。")
    print()
    print(f"  画面　　：{url}")
    print(f"  ログ　　：{LOG_DIR}")
    print("  終わり方：この黒い画面を閉じます")
    asyncio.run(LauncherServer(server_config(settings), url).serve())


if __name__ == "__main__":
    main()
