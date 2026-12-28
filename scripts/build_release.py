"""配布用のフォルダと zip を作る（DSN-0132）。使う人は、Python も Node.js も入れずに起動できる。

    backend\\.venv\\Scripts\\python scripts\\build_release.py

- release/co2-monitor-<版>/ と、同じ名前の zip を作る（どちらも git の対象外）。
- 先に scripts/build-firmware.ps1 で、ファームウェアをビルドしておく。
- Python と部品は、この PC に入っているもの（backend/.venv）を写す。ダウンロードはしない。
- 利用条件の文がない部品や、作った PC の情報が入ったら、失敗にする。
"""

from __future__ import annotations

import compileall
import hashlib
import importlib.metadata
import json
import os
import platform
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path
from py_compile import PycInvalidationMode
from typing import Any, NoReturn, cast

from packaging.requirements import Requirement
from packaging.utils import canonicalize_name

PROJECT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_DIR / "backend"
FRONTEND_DIR = PROJECT_DIR / "frontend"
FIRMWARE_DIR = PROJECT_DIR / "firmware"
TEMPLATE_DIR = Path(__file__).resolve().parent / "release"
OUTPUT_DIR = PROJECT_DIR / "release"

APP_PACKAGE = "co2-monitor"
# 使わない標準ライブラリ（画面の部品、テスト、開発の道具）
UNUSED_STDLIB = {
    "__pycache__",
    "ensurepip",
    "idlelib",
    "site-packages",
    "test",
    "tkinter",
    "turtledemo",
    "venv",
}
UNUSED_DLLS = re.compile(r"^(_tkinter|tcl|tk|_test|_ctypes_test|winsound)", re.IGNORECASE)
PYTHON_FILES = (
    "python.exe",
    "pythonw.exe",
    "python3.dll",
    "vcruntime140.dll",
    "vcruntime140_1.dll",
)
LICENSE_NAME = re.compile(r"^(licen[sc]e|copying|notice|copyrightnotice)", re.IGNORECASE)
# 使う人が開くファイル：置く名前 → 元のファイル
COMMANDS = {
    "起動.cmd": "start.cmd",
    "自動起動を登録.cmd": "autostart-on.cmd",
    "自動起動を解除.cmd": "autostart-off.cmd",
}
WIRING_NAME = "配線図.svg"
# 部品の中に組み込まれていて、部品に利用条件の文が付いていないもの
EMBEDDED_LICENSES = Path(__file__).resolve().parent / "embedded-licenses.txt"
FIRMWARE_SOURCES = (
    "co2-monitor-app.yaml",
    "co2-monitor-base.yaml",
    "partitions.csv",
    "requirements.txt",
)
FIRMWARE_SCRIPTS = (
    "build-firmware.ps1",
    "firmware_licenses.py",
    "noto-sans-jp-license.txt",
)


def fail(message: str) -> NoReturn:
    raise SystemExit(f"中止しました：{message}")


# --- Python と部品 -------------------------------------------------------------


def runtime_distributions() -> list[importlib.metadata.Distribution]:
    """アプリの実行に要る部品（開発の道具は除く）。requirements.lock と版が違えば失敗にする。"""
    lock_text = (BACKEND_DIR / "requirements.lock").read_text(encoding="ascii")
    locked: dict[str, str] = {
        canonicalize_name(name): version
        for name, version in re.findall(r"^([\w.-]+)==(\S+)$", lock_text, re.MULTILINE)
    }
    found: dict[str, importlib.metadata.Distribution] = {}
    visited: set[tuple[str, str]] = set()

    def visit(name: str, extras: set[str]) -> None:
        distribution = importlib.metadata.distribution(name)
        found[canonicalize_name(name)] = distribution
        for extra in ("", *sorted(extras)):
            if (canonicalize_name(name), extra) in visited:
                continue
            visited.add((canonicalize_name(name), extra))
            for text in distribution.requires or []:
                requirement = Requirement(text)
                if requirement.marker is None or requirement.marker.evaluate({"extra": extra}):
                    visit(requirement.name, requirement.extras)

    visit(APP_PACKAGE, set())
    del found[APP_PACKAGE]
    for name, distribution in found.items():
        expected = locked.get(name)
        if distribution.version != expected:
            fail(f"{name} {distribution.version} が requirements.lock（{expected}）と違います")
    return [found[name] for name in sorted(found)]


def copy_python(target: Path) -> None:
    source = Path(sys.base_prefix)
    library = f"python{sys.version_info.major}{sys.version_info.minor}"
    target.mkdir(parents=True)
    for name in (*PYTHON_FILES, f"{library}.dll"):
        shutil.copy2(source / name, target / name)
    shutil.copytree(
        source / "Lib",
        target / "Lib",
        ignore=lambda _, names: [name for name in names if name in UNUSED_STDLIB],
    )
    shutil.copytree(
        source / "DLLs",
        target / "DLLs",
        ignore=lambda _, names: [name for name in names if UNUSED_DLLS.match(name)],
    )
    # この一覧があると、Python は PC に入っているほかの Python の設定や部品を読まない
    (target / f"{library}._pth").write_text(
        "Lib\nDLLs\nsite-packages\n..\\backend\\src\n", encoding="ascii"
    )


def copy_distribution(distribution: importlib.metadata.Distribution, target: Path) -> None:
    for file in distribution.files or []:
        # Scripts の実行ファイル（作った PC のフォルダが入っている）と、変換済みのファイルは写さない
        if ".." in file.parts or "__pycache__" in file.parts or file.name == "direct_url.json":
            continue
        destination = target.joinpath(*file.parts)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(Path(str(distribution.locate_file(file))), destination)


def compile_python(app_dir: Path) -> None:
    """起動を速くするために、変換しておく。作った PC のフォルダは残さない。

    zip の展開でファイルの時刻が変わっても使えるように、時刻は確かめさせない。
    """
    ok = compileall.compile_dir(
        app_dir,
        quiet=1,
        stripdir=str(app_dir),
        invalidation_mode=PycInvalidationMode.UNCHECKED_HASH,
        workers=0,
    )
    if not ok:
        fail("Python のファイルを変換できませんでした")


# --- 画面 ---------------------------------------------------------------------


def build_frontend(target: Path) -> set[str]:
    """画面をビルドする（ふだん使う frontend/dist は変えない）。入った部品の名前を返す。"""
    if not (FRONTEND_DIR / "public/firmware/manifest.json").is_file():
        fail("ファームウェアがありません。先に scripts\\build-firmware.ps1 を実行してください")
    npx = shutil.which("npx")
    if npx is None:
        fail("Node.js が見つかりません")
    subprocess.run([npx, "tsc", "-b"], cwd=FRONTEND_DIR, check=True)
    command = [
        npx,
        "vite",
        "build",
        "--outDir",
        str(target),
        "--emptyOutDir",
        "--sourcemap",
        "hidden",
    ]
    subprocess.run([*command, "--logLevel", "warn"], cwd=FRONTEND_DIR, check=True)
    packages: set[str] = set()
    for source_map in target.rglob("*.map"):
        for source in json.loads(source_map.read_text(encoding="utf-8"))["sources"]:
            # node_modules/@scope/name/... か node_modules/name/...
            if match := re.search(r".*node_modules/((?:@[^/]+/)?[^/]+)/", source):
                packages.add(match.group(1))
        source_map.unlink()
    return packages


# --- 利用条件 -------------------------------------------------------------------


def license_section(title: str, source: str, texts: list[str]) -> str:
    if not texts:
        fail(f"利用条件の文が見つかりません：{title}")
    line = "=" * 78
    return "\n\n".join([f"{line}\n{title}\nソース: {source}\n{line}", *(t.strip() for t in texts)])


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace")


def python_embedded_licenses() -> str:
    """Python に組み込まれた他者のソフトの利用条件（Python に付く文書から写す）。"""
    document = Path(sys.base_prefix) / "Doc/html/_sources/license.rst.txt"
    if not document.is_file():
        fail(f"Python の文書がありません：{document}")
    heading = "Licenses and Acknowledgements for Incorporated Software\n"
    _, found, text = read_text(document).partition(heading)
    if not found:
        fail(f"Python の文書に、組み込まれたソフトの利用条件がありません：{document}")
    return heading + text


def embedded_licenses(distributions: list[importlib.metadata.Distribution]) -> str:
    """部品に組み込まれたものの利用条件。調べた版と違う部品があれば失敗にする。"""
    versions = {distribution.name: distribution.version for distribution in distributions}
    versions["Python"] = platform.python_version()
    text = read_text(EMBEDDED_LICENSES).strip()
    for name, version in re.findall(r"（(\S+) (\S+) の中）$", text, re.MULTILINE):
        if versions.get(name) != version:
            fail(f"{EMBEDDED_LICENSES.name} の {name} {version} が、使う版と違います")
    return text


def python_licenses(distributions: list[importlib.metadata.Distribution]) -> list[str]:
    version = platform.python_version()
    sections = [
        license_section(
            f"Python {version}",
            f"https://www.python.org/downloads/release/python-{version.replace('.', '')}/",
            [read_text(Path(sys.base_prefix) / "LICENSE.txt"), python_embedded_licenses()],
        )
    ]
    for distribution in distributions:
        name, files = distribution.name, distribution.files or []
        license_files = [f for f in files if LICENSE_NAME.match(f.name) and f.suffix != ".py"]
        texts = [read_text(Path(str(distribution.locate_file(f)))) for f in license_files]
        source = f"https://pypi.org/project/{name}/{distribution.version}/#files"
        sections.append(license_section(f"{name} {distribution.version}", source, texts))
    return sections


def package_json(name: str) -> dict[str, Any]:
    text = (FRONTEND_DIR / "node_modules" / name / "package.json").read_text(encoding="utf-8")
    return cast(dict[str, Any], json.loads(text))


def frontend_licenses(packages: set[str]) -> list[str]:
    # JSON だけの部品（esp-flasher-stub など）はソースマップに出ないので、入った部品が使うものも足す
    used = {
        dependency for name in packages for dependency in package_json(name).get("dependencies", {})
    }
    sections = []
    for name in sorted(packages | used):
        folder = FRONTEND_DIR / "node_modules" / name
        version = package_json(name)["version"]
        texts = [read_text(p) for p in sorted(folder.iterdir()) if LICENSE_NAME.match(p.name)]
        source = f"https://www.npmjs.com/package/{name}/v/{version}"
        sections.append(license_section(f"{name} {version}", source, texts))
    return sections


def write_licenses(
    target: Path, distributions: list[importlib.metadata.Distribution], packages: set[str]
) -> None:
    intro = (
        "このフォルダに入っている部品の利用条件\n\n"
        "アプリ自体の利用条件は LICENSE.txt、端末のファームウェアに入っている部品のものは\n"
        "firmware-source\\licenses.txt にあります。部品は、どれも手を加えずに使っています。\n"
        "画面の部品には、その部品が使うもの（実際には入っていないものを含む）も載せています。"
    )
    sections = [intro, *python_licenses(distributions), embedded_licenses(distributions)]
    sections += frontend_licenses(packages)
    # 画面のアイコンと、取得するデータの出典
    sections.append(read_text(PROJECT_DIR / "THIRD_PARTY_NOTICES.md").strip())
    target.write_text("\n\n\n".join(sections) + "\n", encoding="utf-8-sig", newline="\r\n")


# --- 組み立て -------------------------------------------------------------------


def copy_app(app_dir: Path) -> None:
    ignore = shutil.ignore_patterns("__pycache__")
    source = BACKEND_DIR / "src/co2_monitor"
    shutil.copytree(source, app_dir / "backend/src/co2_monitor", ignore=ignore)
    (app_dir / "scripts").mkdir()
    shutil.copy2(PROJECT_DIR / "scripts/register-startup-task.ps1", app_dir / "scripts")


def copy_firmware_source(target: Path) -> None:
    """GPLv3 の部品を含むファームウェアを配るので、対応するソースと、ビルドの手順を付ける。

    ビルドのスクリプトが動くように、リポジトリと同じ配置にする。
    """
    firmware, scripts = target / "firmware", target / "scripts"
    firmware.mkdir(parents=True)
    scripts.mkdir()
    for name in FIRMWARE_SOURCES:
        shutil.copy2(FIRMWARE_DIR / name, firmware / name)
    ignore = shutil.ignore_patterns("__pycache__")
    shutil.copytree(FIRMWARE_DIR / "components", firmware / "components", ignore=ignore)
    for name in FIRMWARE_SCRIPTS:
        shutil.copy2(PROJECT_DIR / "scripts" / name, scripts / name)
    shutil.copy2(FRONTEND_DIR / "public/firmware/licenses.txt", target / "licenses.txt")
    steps = (TEMPLATE_DIR / "build-firmware.txt").read_text(encoding="utf-8")
    (target / "ビルドの手順.txt").write_text(steps, encoding="utf-8-sig", newline="\r\n")


def write_guides(target: Path, version: str) -> None:
    wiring = (PROJECT_DIR / "docs/wiring.svg").read_text(encoding="utf-8")
    guide = (TEMPLATE_DIR / "guide.html").read_text(encoding="utf-8")
    # 図は中に埋め込み、リンクの先は、隣に置くファイルに変える
    for old, new in (
        ("@VERSION@", version),
        ('<img src="../../docs/wiring.svg" alt="配線図">', wiring),
        ('href="../../docs/wiring.svg"', f'href="{WIRING_NAME}"'),
    ):
        if old not in guide:
            fail(f"guide.html に、置き換える場所がありません：{old}")
        guide = guide.replace(old, new)
    (target / WIRING_NAME).write_text(wiring, encoding="utf-8", newline="\n")
    (target / "はじめに.html").write_text(guide, encoding="utf-8", newline="\n")
    shutil.copy2(PROJECT_DIR / "LICENSE", target / "LICENSE.txt")
    for name, source in COMMANDS.items():
        # コマンドプロンプトは、日本語の Windows の文字コードと CRLF で読む
        text = (TEMPLATE_DIR / source).read_text(encoding="utf-8")
        (target / name).write_text(text, encoding="cp932", newline="\r\n")


def check_no_private_data(target: Path) -> None:
    """作った PC の情報と、秘密の値が入っていないことを確かめる。"""
    words = {f"Users\\{os.environ['USERNAME']}", f"Users/{os.environ['USERNAME']}"}
    words |= {os.environ["COMPUTERNAME"], str(PROJECT_DIR), PROJECT_DIR.as_posix()}
    words |= secret_values()
    needles = [w.lower().encode(encoding) for w in words for encoding in ("utf-8", "utf-16-le")]
    for file in target.rglob("*"):
        if not file.is_file():
            continue
        if file.name in {".env", "secrets.yaml", "my-device.yaml"} or ".db" in file.suffixes:
            fail(f"入れてはいけないファイルです：{file.relative_to(target)}")
        content = file.read_bytes().lower()
        if any(needle in content for needle in needles):
            fail(f"作った PC の情報か、秘密の値が入っています：{file.relative_to(target)}")


def secret_values() -> set[str]:
    """この PC で使っている秘密の値（表示はしない）。"""
    values: set[str] = set()
    for path in (BACKEND_DIR / ".env", FIRMWARE_DIR / "secrets.yaml"):
        if path.is_file():
            pattern = r"^\s*(?:DEVICE_API_KEY=|\w+:\s*)[\"']?([^\"'\r\n]{8,})"
            values |= set(re.findall(pattern, path.read_text(encoding="utf-8"), re.MULTILINE))
    return values


def make_zip(folder: Path) -> Path:
    archive = folder.with_name(f"{folder.name}.zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as bundle:
        for file in sorted(folder.rglob("*")):
            if file.is_file():
                bundle.write(file, Path(folder.name) / file.relative_to(folder))
    return archive


def main() -> None:
    version = importlib.metadata.version(APP_PACKAGE)
    manifest_file = FRONTEND_DIR / "public/firmware/manifest.json"
    if manifest_file.is_file():
        firmware_version = json.loads(manifest_file.read_text(encoding="utf-8"))["version"]
        if firmware_version != version:
            fail(f"ファームウェアの版（{firmware_version}）が、アプリの版（{version}）と違います")

    target = OUTPUT_DIR / f"co2-monitor-{version}"
    if target.exists():
        shutil.rmtree(target)
    app_dir = target / "app"
    distributions = runtime_distributions()

    packages = build_frontend(app_dir / "frontend/dist")
    copy_python(app_dir / "python")
    for distribution in distributions:
        copy_distribution(distribution, app_dir / "python/site-packages")
    copy_app(app_dir)
    compile_python(app_dir)
    (app_dir / "bundle.json").write_text(json.dumps({"version": version}) + "\n", encoding="utf-8")
    copy_firmware_source(target / "firmware-source")
    write_guides(target, version)
    write_licenses(target / "ライセンス.txt", distributions, packages)
    check_no_private_data(target)

    archive = make_zip(target)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    print(f"フォルダ：{target}")
    print(f"zip　　 ：{archive}（{archive.stat().st_size / 1024**2:.1f} MB）")
    print(f"SHA-256 ：{digest}")


if __name__ == "__main__":
    main()
