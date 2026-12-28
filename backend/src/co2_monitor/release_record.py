"""起動記録の書き込み（FR-0084）。

動いているプロセスがどの版のコードかを、あとから確かめるための記録。フォルダの中のコードは
起動したあとに変わることがあるので、起動したときの Git の版を、プロセス自身に書かせる。
設定（RELEASE_RECORD）で有効にしたときだけ書く。
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Final

RUN_RECORD_FILE: Final = "run.json"
RECORD_FORMAT: Final = 1
# 40 桁（SHA-1）か 64 桁（SHA-256）の小文字の 16 進数
COMMIT_HASH: Final = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
# git が応答しないときに、記録を待たせ続けないため
GIT_TIMEOUT_S: Final = 10


@dataclass(frozen=True)
class Revision:
    """記録した Git の版。確かめられなかった値は None。"""

    commit: str | None
    dirty: bool | None


def _run_git(repo_dir: Path, *args: str) -> subprocess.CompletedProcess[bytes] | None:
    """git を呼ぶ（シェルは介さない）。呼べなかったとき（git がない、時間切れ）は None。"""
    try:
        return subprocess.run(
            ["git", "-C", str(repo_dir), *args],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=GIT_TIMEOUT_S,
            check=False,
            # pythonw.exe（タスクスケジューラから起動）から呼んでも、コンソールの窓を出さない
            # （Windows にだけある値）
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return None


def _head_commit(repo_dir: Path) -> str | None:
    result = _run_git(repo_dir, "rev-parse", "--verify", "-q", "HEAD")
    if result is None or result.returncode != 0:
        return None
    commit = result.stdout.decode("ascii", errors="replace").strip()
    return commit if COMMIT_HASH.fullmatch(commit) else None


def _has_uncommitted_changes(repo_dir: Path) -> bool | None:
    """追跡しているファイルに未コミットの変更があるか。"""
    result = _run_git(
        repo_dir, "--no-optional-locks", "status", "--porcelain", "--untracked-files=no"
    )
    if result is None or result.returncode != 0:
        return None
    return result.stdout.strip() != b""


def write_run_record(
    release_dir: Path, repo_dir: Path, pid: int, recorded_at: dt.datetime
) -> Revision:
    """起動記録を release_dir の run.json に書く。

    Git の版を取得できなくても、commit と dirty を None にして書く。
    書きかけのファイルを読まれないよう、一時ファイルに書いてから置き換える。
    """
    commit = _head_commit(repo_dir)
    dirty = None if commit is None else _has_uncommitted_changes(repo_dir)
    # 形式にない項目（パス・ブランチ名など）は書かない
    record = {
        "format": RECORD_FORMAT,
        "pid": pid,
        "recordedAt": recorded_at.isoformat(),
        "commit": commit,
        "dirty": dirty,
    }
    release_dir.mkdir(parents=True, exist_ok=True)
    file = release_dir / RUN_RECORD_FILE
    temp = release_dir / f"{RUN_RECORD_FILE}.tmp"
    temp.write_text(f"{json.dumps(record)}\n", encoding="utf-8")
    temp.replace(file)
    return Revision(commit=commit, dirty=dirty)
