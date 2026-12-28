"""requirements.lock のとおりに部品を入れられることのテスト。"""

from __future__ import annotations

import pytest

from co2_monitor.config import PROJECT_DIR


@pytest.mark.parametrize("name", ["backend/requirements.lock", "firmware/requirements.txt"])
def test_requirements_files_are_ascii(name: str) -> None:
    # 日本語版 Windows の古い pip（25.0 より前）は CP932 として読むので、日本語があると失敗する
    assert (PROJECT_DIR / name).read_bytes().isascii()
