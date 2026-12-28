"""端末の API の鍵の用意と、端末への設定（DSN-0054 / FR-0009）。

鍵は `.env` の DEVICE_API_KEY か、画面から端末を準備したときに作ったもの（DB）を使う。
"""

from __future__ import annotations

import asyncio
import base64
import datetime as dt
import logging
import secrets
from collections.abc import Awaitable, Callable
from typing import Protocol

from co2_monitor.config import DEVICE_API_KEY_BYTES

logger = logging.getLogger(__name__)


class DeviceKeyStore(Protocol):
    """鍵の保存先（repositories.DeviceKeyRepository）。"""

    async def get_paired(self) -> str | None: ...

    async def get_or_add(self, new_key: str) -> str: ...

    async def mark_paired(self, at: dt.datetime) -> None: ...


def generate_key() -> str:
    """ESPHome の鍵（32 バイトの乱数を base64 にしたもの）。"""
    return base64.b64encode(secrets.token_bytes(DEVICE_API_KEY_BYTES)).decode()


class DevicePairing:
    def __init__(
        self,
        store: DeviceKeyStore,
        *,
        fixed_key: str | None,
        set_key: Callable[[str], Awaitable[None]],
    ) -> None:
        """fixed_key：`.env` に書いた鍵。set_key：端末をこの鍵でつながるようにする処理。"""
        self._store = store
        self._fixed_key = fixed_key
        self._set_key = set_key
        self._pairing = asyncio.Lock()

    async def current_key(self) -> str | None:
        """端末につなぐ鍵。端末をまだ準備していなければ None。"""
        return self._fixed_key or await self._store.get_paired()

    async def pair(self) -> None:
        """端末に鍵を設定する。同じ鍵が入っていれば、つながることだけを確かめる。

        できなければ DevicePairingError。
        """
        async with self._pairing:
            if self._fixed_key is not None:
                await self._set_key(self._fixed_key)
            else:
                # 端末に設定したあとで失っては困るので、先に保存する
                await self._set_key(await self._store.get_or_add(generate_key()))
                await self._store.mark_paired(dt.datetime.now(dt.UTC))
        logger.info("The device accepts the API key")
