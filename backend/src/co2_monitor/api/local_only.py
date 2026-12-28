"""別のサイトからの要求を断る（DSN-0120 / NFR-0010）。

待ち受けを自分の PC だけにしても、ブラウザで開いた別のサイトからは要求を送れる。
次のどちらかに当たる要求は、処理をせずに 403 を返す。

- Host が自分の PC でない：別のサイトの名前を 127.0.0.1 に向け直して、記録を読み出す方法を防ぐ
- Origin が自分の PC でない：別のサイトのページから、設定の変更などを実行する方法を防ぐ

ブラウザ以外（Origin を付けない道具）からの要求は、Host だけを確かめる。

別のサイトのページの中にこの画面を埋め込む要求には Origin が付かないので、上の確認では断れない。
すべての応答に埋め込みを禁じるヘッダーを付け、見えない画面を押させて操作する方法を防ぐ。
"""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import Final
from urllib.parse import urlsplit

from starlette.datastructures import Headers, MutableHeaders
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send

# 別のページへの埋め込みを禁じる（X-Frame-Options は frame-ancestors を知らないブラウザのため）
_NO_FRAMING_HEADERS: Final = {
    "Content-Security-Policy": "frame-ancestors 'none'",
    "X-Frame-Options": "DENY",
}


def _hostname(url: str) -> str | None:
    """URL のホスト名（小文字。ポートは除く）。読めなければ None。"""
    try:
        return urlsplit(url).hostname
    except ValueError:
        return None


class LocalOnlyMiddleware:
    def __init__(self, app: ASGIApp, *, allowed_hostnames: AbstractSet[str]) -> None:
        self._app = app
        self._allowed = allowed_hostnames

    def _is_allowed(self, headers: Headers) -> bool:
        if _hostname(f"//{headers.get('host', '')}") not in self._allowed:
            return False
        origin = headers.get("origin")
        return origin is None or _hostname(origin) in self._allowed

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http" and not self._is_allowed(Headers(scope=scope)):
            response = JSONResponse(
                status_code=403,
                content={"detail": "Requests are accepted only from this computer"},
            )
            await response(scope, receive, send)
            return
        await self._app(scope, receive, send)


class NoFramingMiddleware:
    """すべての応答に、別のページへの埋め込みを禁じるヘッダーを付ける。"""

    def __init__(self, app: ASGIApp) -> None:
        self._app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                MutableHeaders(scope=message).update(_NO_FRAMING_HEADERS)
            await send(message)

        await self._app(scope, receive, send_with_headers)
