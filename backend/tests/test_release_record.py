"""起動記録の書き込み（FR-0084）のテスト。

記録は一時フォルダに書き、リポジトリの .release には書かない。
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from pathlib import Path
from typing import Any

import pytest

from co2_monitor.release_record import RUN_RECORD_FILE, Revision, write_run_record

PID = 4321
RECORDED_AT = dt.datetime(2026, 12, 5, 1, 0, 3, 123000, tzinfo=dt.UTC)
# 記録は小さいままにする
MAX_RECORD_BYTES = 4096
# 利用者の git の設定（グローバル）は変えない。テストに要る値は、このコマンドだけに渡す
# （改行の変換の警告を出さない・署名しない）
GIT_TEST_CONFIG = (
    "-c",
    "user.name=test",
    "-c",
    "user.email=test@example.invalid",
    "-c",
    "commit.gpgsign=false",
    "-c",
    "core.autocrlf=false",
)


def git(repo: Path, *args: str) -> str:
    command = ["git", "-C", str(repo), *GIT_TEST_CONFIG, *args]
    return subprocess.run(command, capture_output=True, check=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    path = tmp_path / "repo"
    path.mkdir()
    git(path, "init", "-q")
    (path / "tracked.txt").write_text("a\n", encoding="utf-8")
    git(path, "add", "tracked.txt")
    git(path, "commit", "-q", "-m", "init")
    return path


@pytest.fixture
def release_dir(tmp_path: Path) -> Path:
    return tmp_path / "release"


def read_record(release_dir: Path) -> dict[str, Any]:
    record: dict[str, Any] = json.loads((release_dir / RUN_RECORD_FILE).read_text(encoding="utf-8"))
    return record


def test_writes_only_the_format_fields(repo: Path, release_dir: Path) -> None:
    revision = write_run_record(release_dir, repo, PID, RECORDED_AT)
    head = git(repo, "rev-parse", "HEAD")

    assert read_record(release_dir) == {
        "format": 1,
        "pid": PID,
        "recordedAt": "2026-12-05T01:00:03.123000+00:00",
        "commit": head,
        "dirty": False,
    }
    assert revision == Revision(commit=head, dirty=False)
    assert re.fullmatch(r"[0-9a-f]{40}|[0-9a-f]{64}", head)


def test_record_is_within_the_size_limit(repo: Path, release_dir: Path) -> None:
    write_run_record(release_dir, repo, PID, RECORDED_AT)

    assert (release_dir / RUN_RECORD_FILE).stat().st_size <= MAX_RECORD_BYTES


def test_a_tracked_change_is_dirty(repo: Path, release_dir: Path) -> None:
    (repo / "tracked.txt").write_text("b\n", encoding="utf-8")

    assert write_run_record(release_dir, repo, PID, RECORDED_AT).dirty is True
    assert read_record(release_dir)["dirty"] is True


def test_an_untracked_file_is_not_dirty(repo: Path, release_dir: Path) -> None:
    (repo / "untracked.txt").write_text("c\n", encoding="utf-8")

    assert write_run_record(release_dir, repo, PID, RECORDED_AT).dirty is False


def test_outside_a_repository_writes_nulls(tmp_path: Path, release_dir: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()

    assert write_run_record(release_dir, outside, PID, RECORDED_AT) == Revision(None, None)
    record = read_record(release_dir)
    assert (record["commit"], record["dirty"], record["pid"]) == (None, None, PID)


def test_without_git_writes_nulls(
    repo: Path, release_dir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # タスクスケジューラから起動したときに、PATH に git がない場合
    monkeypatch.setenv("PATH", "")

    assert write_run_record(release_dir, repo, PID, RECORDED_AT) == Revision(None, None)
    assert read_record(release_dir)["commit"] is None


def test_leaves_no_temporary_file(repo: Path, release_dir: Path) -> None:
    write_run_record(release_dir, repo, PID, RECORDED_AT)

    assert [p.name for p in release_dir.iterdir()] == [RUN_RECORD_FILE]


def test_replaces_the_previous_record(repo: Path, release_dir: Path) -> None:
    write_run_record(release_dir, repo, PID, RECORDED_AT)
    write_run_record(release_dir, repo, PID + 1, RECORDED_AT)

    assert read_record(release_dir)["pid"] == PID + 1


def test_creates_a_missing_folder(repo: Path, tmp_path: Path) -> None:
    nested = tmp_path / "a" / "b"

    write_run_record(nested, repo, PID, RECORDED_AT)

    assert (nested / RUN_RECORD_FILE).is_file()


def test_works_without_the_windows_only_flag(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delattr(subprocess, "CREATE_NO_WINDOW", raising=False)

    # git のリポジトリではないフォルダなので、版は確かめられない
    revision = write_run_record(tmp_path / ".release", tmp_path, PID, RECORDED_AT)

    assert revision == Revision(commit=None, dirty=None)
