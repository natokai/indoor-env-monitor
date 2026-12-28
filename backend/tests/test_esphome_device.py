"""端末の ESPHome API への接続（DSN-0012 / DSN-0011）のテスト。

aioesphomeapi の APIClient を偽物に差し替える。
"""

from __future__ import annotations

import json
from typing import Any, ClassVar

import pytest
from aioesphomeapi.core import ZERO_NOISE_PSK, InvalidEncryptionKeyAPIError, SocketAPIError
from aioesphomeapi.model import (
    ConnectionClosedEvent,
    DisconnectReason,
    ExecuteServiceResponse,
    UserService,
)

from co2_monitor.integrations import esphome_device
from co2_monitor.integrations.device_protocol import FORMAT_VERSION
from co2_monitor.integrations.esphome_device import (
    DeviceConnectionError,
    DeviceEndpoint,
    open_session,
    set_device_key,
)
from co2_monitor.models import DevicePairingError

ENDPOINT = DeviceEndpoint(
    host="co2-monitor.local",
    port=6053,
    encryption_key="a2V5",
    device_name="co2-monitor",
    read_action="read_records",
    connect_timeout_s=1.0,
    request_timeout_s=1.0,
)
READ_ACTION = UserService.from_dict({"name": "read_records", "key": 11})
STATUS_ONLY = json.dumps(
    {
        "version": FORMAT_VERSION,
        "log_uid": 1,
        "boot": 3,
        "uptime_s": 60,
        "oldest_id": 1,
        "next_id": 1,
        "resume_id": 1,
        "records": [],
    }
).encode()


class FakeClient:
    """aioesphomeapi.client.APIClient の代わり。作られたものを instances に残す。"""

    instances: ClassVar[list[FakeClient]] = []
    connect_error: ClassVar[Exception | None] = None
    services: ClassVar[list[UserService]] = [READ_ACTION]
    response: ClassVar[ExecuteServiceResponse] = ExecuteServiceResponse.from_dict(
        {"success": True, "response_data": STATUS_ONLY}
    )

    def __init__(self, address: str, port: int, password: str | None, **kwargs: Any) -> None:
        self.address = address
        self.port = port
        self.kwargs = kwargs
        self.calls: list[tuple[str, Any]] = []
        self.disconnected = False
        self.force_disconnected = False
        FakeClient.instances.append(self)

    async def connect(self, login: bool) -> None:
        if self.connect_error is not None:
            raise self.connect_error

    async def list_entities_services(self) -> tuple[list[Any], list[UserService]]:
        return [], self.services

    async def execute_service(
        self, service: UserService, data: dict[str, Any], **kwargs: Any
    ) -> ExecuteServiceResponse:
        self.calls.append(("execute", (service.key, data, kwargs["return_response"])))
        return self.response

    async def disconnect(self) -> None:
        self.disconnected = True

    def force_disconnect(self) -> None:
        self.force_disconnected = True


@pytest.fixture(autouse=True)
def fake_client(monkeypatch: pytest.MonkeyPatch) -> type[FakeClient]:
    monkeypatch.setattr(FakeClient, "instances", [])
    monkeypatch.setattr(esphome_device, "APIClient", FakeClient)
    return FakeClient


async def test_session_reads_records() -> None:
    async with open_session(ENDPOINT) as session:
        batch = await session.read_records(5, 256)

    [client] = FakeClient.instances
    # 鍵と、確かめる名前を渡してつなぐ
    assert (client.address, client.port) == ("co2-monitor.local", 6053)
    assert client.kwargs["noise_psk"] == "a2V5"
    assert client.kwargs["expected_name"] == "co2-monitor"
    assert client.calls == [("execute", (11, {"from_id": 5, "max_count": 256}, True))]
    assert batch.status.boot == 3
    assert client.disconnected


async def test_wrong_key_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeClient, "connect_error", InvalidEncryptionKeyAPIError("bad key"))

    with pytest.raises(DeviceConnectionError, match="DEVICE_API_KEY"):
        async with open_session(ENDPOINT):
            pass

    assert FakeClient.instances[0].force_disconnected


async def test_unreachable_device_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeClient, "connect_error", SocketAPIError("no route to host"))

    with pytest.raises(DeviceConnectionError, match=r"co2-monitor\.local:6053"):
        async with open_session(ENDPOINT):
            pass


async def test_firmware_without_the_action_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeClient, "services", [])

    with pytest.raises(DeviceConnectionError, match="update the firmware"):
        async with open_session(ENDPOINT):
            pass

    assert FakeClient.instances[0].disconnected


async def test_failed_action_is_reported(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        FakeClient,
        "response",
        ExecuteServiceResponse.from_dict(
            {"success": False, "error_message": "record log unavailable"}
        ),
    )

    async with open_session(ENDPOINT) as session:
        with pytest.raises(DeviceConnectionError, match="record log unavailable"):
            await session.read_records(1, 256)


class FakeKeyDevice:
    """鍵を1つ覚える端末。APIClient の代わりに、この端末につなぐものを create で作る。"""

    def __init__(self, key: str) -> None:
        self.key = key
        self.window_open = True
        self.accepts_new_key = True
        self.clients: list[FakeKeyClient] = []

    def create(self, address: str, port: int, password: str | None, **kwargs: Any) -> FakeKeyClient:
        client = FakeKeyClient(self, kwargs["noise_psk"])
        self.clients.append(client)
        return client


class FakeKeyClient:
    def __init__(self, device: FakeKeyDevice, key: str) -> None:
        self._device = device
        self.key = key
        self._on_close: Any = None
        self.closed = False

    def add_connection_closed_callback(self, callback: Any) -> None:
        self._on_close = callback

    async def connect(self, login: bool) -> None:
        if self.key != self._device.key:
            raise InvalidEncryptionKeyAPIError("bad key")
        if self.key == ZERO_NOISE_PSK and not self._device.window_open:
            self._on_close(ConnectionClosedEvent(reason=DisconnectReason.PROVISIONING_CLOSED))
            raise SocketAPIError("closed")

    async def noise_encryption_set_key(self, key: bytes) -> bool:
        if self._device.accepts_new_key:
            self._device.key = key.decode()
        return self._device.accepts_new_key

    async def disconnect(self) -> None:
        self.closed = True

    def force_disconnect(self) -> None:
        self.closed = True


@pytest.fixture
def new_device(monkeypatch: pytest.MonkeyPatch) -> FakeKeyDevice:
    device = FakeKeyDevice(ZERO_NOISE_PSK)
    monkeypatch.setattr(esphome_device, "APIClient", device.create)
    return device


async def test_a_new_device_receives_the_key(new_device: FakeKeyDevice) -> None:
    await set_device_key(ENDPOINT)

    assert new_device.key == ENDPOINT.encryption_key
    # 自分の鍵で試し、仮の鍵で渡し、渡した鍵でつながることを確かめる
    assert [client.key for client in new_device.clients] == ["a2V5", ZERO_NOISE_PSK, "a2V5"]
    assert all(client.closed for client in new_device.clients)


async def test_a_device_with_the_same_key_is_left_as_it_is(new_device: FakeKeyDevice) -> None:
    new_device.key = ENDPOINT.encryption_key

    await set_device_key(ENDPOINT)

    assert [client.key for client in new_device.clients] == ["a2V5"]


async def test_a_device_with_another_key_is_reported(new_device: FakeKeyDevice) -> None:
    new_device.key = "b3RoZXI="

    with pytest.raises(DevicePairingError, match="key_mismatch"):
        await set_device_key(ENDPOINT)

    assert new_device.key == "b3RoZXI="
    assert all(client.closed for client in new_device.clients)


@pytest.mark.parametrize("state", [{"window_open": False}, {"accepts_new_key": False}])
async def test_a_closed_window_is_reported(
    new_device: FakeKeyDevice, state: dict[str, bool]
) -> None:
    vars(new_device).update(state)

    with pytest.raises(DevicePairingError, match="window_closed"):
        await set_device_key(ENDPOINT)

    assert all(client.closed for client in new_device.clients)


async def test_pairing_reports_an_unreachable_device(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(FakeClient, "connect_error", SocketAPIError("no route to host"))

    with pytest.raises(DevicePairingError, match="unreachable"):
        await set_device_key(ENDPOINT)

    assert FakeClient.instances[0].force_disconnected
