"""端末の鍵の用意と設定（DSN-0054 / FR-0009）のテスト。一時フォルダの SQLite を使う。"""

from __future__ import annotations

import asyncio
import base64

import pytest

from co2_monitor.database import Database
from co2_monitor.models import DevicePairingError, DevicePairingErrorCode
from co2_monitor.repositories import DeviceKeyRepository
from co2_monitor.services.device_pairing import DevicePairing
from tests.factories import TEST_API_KEY


class FakeDevice:
    """最初に受け取った鍵を覚え、ほかの鍵を断る端末。"""

    def __init__(self) -> None:
        self.key: str | None = None
        self.reachable = True
        self.lose_answer = False  # 鍵は受け取ったが、返事が届かない

    async def set_key(self, key: str) -> None:
        await asyncio.sleep(0)
        if not self.reachable:
            raise DevicePairingError(DevicePairingErrorCode.UNREACHABLE)
        if self.key not in (None, key):
            raise DevicePairingError(DevicePairingErrorCode.KEY_MISMATCH)
        self.key = key
        if self.lose_answer:
            raise DevicePairingError(DevicePairingErrorCode.UNREACHABLE)


@pytest.fixture
def device() -> FakeDevice:
    return FakeDevice()


def make_pairing(
    database: Database, device: FakeDevice, fixed_key: str | None = None
) -> DevicePairing:
    return DevicePairing(DeviceKeyRepository(database), fixed_key=fixed_key, set_key=device.set_key)


async def test_there_is_no_key_until_the_device_is_set_up(
    database: Database, device: FakeDevice
) -> None:
    assert await make_pairing(database, device).current_key() is None


async def test_a_new_key_is_kept_after_a_restart(database: Database, device: FakeDevice) -> None:
    await make_pairing(database, device).pair()

    assert device.key is not None
    assert len(base64.b64decode(device.key, validate=True)) == 32
    assert await make_pairing(database, device).current_key() == device.key


async def test_setting_up_again_keeps_the_key(database: Database, device: FakeDevice) -> None:
    pairing = make_pairing(database, device)
    await pairing.pair()
    first = device.key

    device.key = None  # 端末を消して、書き込み直した
    await pairing.pair()

    assert device.key == first


async def test_a_failed_setup_leaves_the_device_not_set_up(
    database: Database, device: FakeDevice
) -> None:
    device.reachable = False
    pairing = make_pairing(database, device)

    with pytest.raises(DevicePairingError, match="unreachable"):
        await pairing.pair()

    assert await pairing.current_key() is None


async def test_the_key_is_not_lost_when_the_answer_is(
    database: Database, device: FakeDevice
) -> None:
    device.lose_answer = True
    with pytest.raises(DevicePairingError):
        await make_pairing(database, device).pair()

    device.lose_answer = False
    pairing = make_pairing(database, device)
    await pairing.pair()

    assert await pairing.current_key() == device.key


async def test_two_requests_use_the_same_key(database: Database, device: FakeDevice) -> None:
    pairing = make_pairing(database, device)

    await asyncio.gather(pairing.pair(), pairing.pair())

    assert await pairing.current_key() == device.key


async def test_the_key_in_env_is_used_as_it_is(database: Database, device: FakeDevice) -> None:
    pairing = make_pairing(database, device, TEST_API_KEY)
    assert await pairing.current_key() == TEST_API_KEY

    await pairing.pair()

    assert device.key == TEST_API_KEY
    assert await make_pairing(database, device).current_key() is None  # DB には残さない
