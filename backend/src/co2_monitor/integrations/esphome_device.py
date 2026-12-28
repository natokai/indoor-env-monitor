"""端末の ESPHome API との接続（DSN-0012 / DSN-0011）。

aioesphomeapi で、端末の API に鍵で暗号化した接続を開く。端末の名前も確かめるので、
鍵の合わない機器や、名前の違う機器にはつながらない。接続は取り込みのときだけ開いて閉じる。
配布用のファームウェアには鍵が入っていないので、画面から準備するときに設定する（DSN-0055）。
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from typing import Final

from aioesphomeapi.client import APIClient
from aioesphomeapi.core import (
    ZERO_NOISE_PSK,
    APIConnectionError,
    InvalidEncryptionKeyAPIError,
)
from aioesphomeapi.model import ConnectionClosedEvent, DisconnectReason, UserService

from co2_monitor.integrations.device_protocol import (
    DeviceResponseError,
    RecordBatch,
    parse_records_response,
)
from co2_monitor.models import DevicePairingError, DevicePairingErrorCode

logger = logging.getLogger(__name__)

_CLIENT_INFO: Final = "co2-monitor-backend"


class DeviceConnectionError(RuntimeError):
    """端末に届かない・鍵や名前が合わない・応答が来ない・応答がおかしい。"""


class DeviceNotPairedError(RuntimeError):
    """端末をまだ準備していないので、つなぐ鍵がない（DSN-0063）。"""


@dataclass(frozen=True, slots=True)
class DeviceEndpoint:
    """接続先と、端末の YAML で決めた名前。"""

    host: str
    port: int
    encryption_key: str = field(repr=False)
    device_name: str
    read_action: str
    connect_timeout_s: float
    request_timeout_s: float


class EsphomeSession:
    """端末への接続1本。記録の読み出しに使う。"""

    def __init__(
        self, client: APIClient, endpoint: DeviceEndpoint, read_action: UserService
    ) -> None:
        self._client = client
        self._endpoint = endpoint
        self._read_action = read_action

    async def read_records(self, from_id: int, max_count: int) -> RecordBatch:
        """from_id 以降の記録を最大 max_count 件読む（0 件なら状態だけ）。"""
        try:
            response = await self._client.execute_service(
                self._read_action,
                {"from_id": from_id, "max_count": max_count},
                return_response=True,
                timeout=self._endpoint.request_timeout_s,
            )
        except (APIConnectionError, TimeoutError) as exc:
            raise DeviceConnectionError(f"reading records failed: {exc!r}") from exc
        if response is None or not response.success:
            reason = response.error_message if response is not None else "no response"
            raise DeviceConnectionError(f"device could not read records: {reason}")
        try:
            return parse_records_response(response.response_data)
        except DeviceResponseError as exc:
            raise DeviceConnectionError(str(exc)) from exc


@asynccontextmanager
async def open_session(endpoint: DeviceEndpoint) -> AsyncIterator[EsphomeSession]:
    """端末につなぎ、抜けるときに閉じる。つながらなければ DeviceConnectionError。"""
    client = _create_client(endpoint, endpoint.encryption_key)
    try:
        async with asyncio.timeout(endpoint.connect_timeout_s):
            await client.connect(login=True)
            _, services = await client.list_entities_services()
    except InvalidEncryptionKeyAPIError as exc:
        client.force_disconnect()
        raise DeviceConnectionError(
            "encryption key does not match the device "
            "(check DEVICE_API_KEY, or set up the device again)"
        ) from exc
    except (APIConnectionError, TimeoutError) as exc:
        client.force_disconnect()
        raise DeviceConnectionError(
            f"could not connect to {endpoint.host}:{endpoint.port}: {exc!r}"
        ) from exc

    try:
        read_action = next((s for s in services if s.name == endpoint.read_action), None)
        if read_action is None:
            raise DeviceConnectionError(
                f"device has no action {endpoint.read_action!r}; update the firmware"
            )
        yield EsphomeSession(client, endpoint, read_action)
    finally:
        await _disconnect(client, endpoint)


async def set_device_key(endpoint: DeviceEndpoint) -> None:
    """端末が endpoint の鍵でつながるようにする（DSN-0055）。できなければ DevicePairingError。

    まだ鍵のない端末は、公開されている仮の鍵（すべて 0）で暗号化した接続だけで、鍵を受け取る。
    仮の鍵では相手を確かめられないので、端末側が、受け付ける時間を電源を入れた直後に限っている。
    """
    if await _accepts_key(endpoint):
        return
    await _send_key(endpoint)
    if not await _accepts_key(endpoint):
        raise DevicePairingError(DevicePairingErrorCode.KEY_MISMATCH)


async def _accepts_key(endpoint: DeviceEndpoint) -> bool:
    client = _create_client(endpoint, endpoint.encryption_key)
    try:
        async with asyncio.timeout(endpoint.connect_timeout_s):
            await client.connect(login=True)
    except InvalidEncryptionKeyAPIError:
        client.force_disconnect()
        return False
    except (APIConnectionError, TimeoutError) as exc:
        client.force_disconnect()
        logger.warning("Could not connect to the device to check the key: %r", exc)
        raise DevicePairingError(DevicePairingErrorCode.UNREACHABLE) from exc
    await _disconnect(client, endpoint)
    return True


async def _send_key(endpoint: DeviceEndpoint) -> None:
    client = _create_client(endpoint, ZERO_NOISE_PSK)
    closed_by_device: list[DisconnectReason | None] = []

    def remember_reason(event: ConnectionClosedEvent) -> None:
        closed_by_device.append(event.reason)

    client.add_connection_closed_callback(remember_reason)
    try:
        async with asyncio.timeout(endpoint.connect_timeout_s):
            await client.connect(login=True)
            accepted = await client.noise_encryption_set_key(endpoint.encryption_key.encode())
    except InvalidEncryptionKeyAPIError as exc:
        client.force_disconnect()
        raise DevicePairingError(DevicePairingErrorCode.KEY_MISMATCH) from exc
    except (APIConnectionError, TimeoutError) as exc:
        client.force_disconnect()
        logger.warning("Could not send the key to the device: %r", exc)
        if DisconnectReason.PROVISIONING_CLOSED in closed_by_device:
            raise DevicePairingError(DevicePairingErrorCode.WINDOW_CLOSED) from exc
        raise DevicePairingError(DevicePairingErrorCode.UNREACHABLE) from exc
    await _disconnect(client, endpoint)
    if not accepted:
        raise DevicePairingError(DevicePairingErrorCode.WINDOW_CLOSED)


def _create_client(endpoint: DeviceEndpoint, key: str) -> APIClient:
    return APIClient(
        endpoint.host,
        endpoint.port,
        None,
        client_info=_CLIENT_INFO,
        noise_psk=key,
        expected_name=endpoint.device_name,
    )


async def _disconnect(client: APIClient, endpoint: DeviceEndpoint) -> None:
    with contextlib.suppress(APIConnectionError, TimeoutError):
        async with asyncio.timeout(endpoint.request_timeout_s):
            await client.disconnect()
