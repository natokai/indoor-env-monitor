"""配布用のファームウェアに入る部品の、利用条件の一覧を作る（scripts/build-firmware.ps1 から使う）。

    python firmware_licenses.py <ビルドのフォルダ> <ESP-IDF のフォルダ> <書き出すファイル>

ビルドに使われた部品を調べ、利用条件の文が見つからない部品があれば失敗にする。
"""

from __future__ import annotations

import importlib.metadata
import json
import re
import sys
from pathlib import Path

LICENSE_NAME = re.compile(r"^(licen[sc]e|copying|notice)", re.IGNORECASE)
# 部品の名前（managed_components のフォルダ名）と、使った版のソースの入手先
SOURCES = {
    "bblanchon__arduinojson": "https://components.espressif.com/components/bblanchon/arduinojson/versions/{version}",
    "esphome__libsodium": "https://components.espressif.com/components/esphome/libsodium/versions/{version}",
    "esphome__noise-c": "https://components.espressif.com/components/esphome/noise-c/versions/{version}",
    "espressif__mdns": "https://components.espressif.com/components/espressif/mdns/versions/{version}",
}
# Improv の部品の名前。co2-monitor-app.yaml の libraries に書いたリポジトリの名前になる
IMPROV_COMPONENT = "sdk-cpp"
FONT_LICENSE = Path(__file__).resolve().parent / "noto-sans-jp-license.txt"


def license_files(folder: Path) -> list[Path]:
    files = sorted(p for p in folder.iterdir() if p.is_file() and LICENSE_NAME.match(p.name))
    if not files:
        raise SystemExit(f"利用条件の文が見つかりません: {folder}")
    return files


def section(title: str, source: str, files: list[Path]) -> str:
    texts = [f.read_text(encoding="utf-8", errors="replace").strip() for f in files]
    return "\n\n".join(["=" * 78 + f"\n{title}\nソース: {source}\n" + "=" * 78, *texts])


def locked_versions(build_dir: Path) -> dict[str, str]:
    """dependencies.lock にある、部品の名前と版。"""
    text = (
        (build_dir / "dependencies.lock")
        .read_text(encoding="utf-8")
        .split("direct_dependencies:")[0]
    )
    entries = re.split(r"^  (?=\S)", text, flags=re.MULTILINE)[1:]
    versions = {}
    for entry in entries:
        version = re.search(r"^    version: '?([^'\n]+)", entry, re.MULTILINE)
        assert version is not None, entry
        versions[entry.split(":\n", 1)[0].replace("/", "__")] = version.group(1)
    return versions


def improv_section(build_dir: Path) -> str:
    # ESPHome は Improv を managed_components の外に置くので、コンパイルしたファイルの場所からたどる
    project = json.loads((build_dir / "build/project_description.json").read_text(encoding="utf-8"))
    compiled = Path(project["build_component_info"][IMPROV_COMPONENT]["sources"][0])
    folder = next(p for p in compiled.parents if (p / "library.json").is_file())
    version = json.loads((folder / "library.json").read_text(encoding="utf-8"))["version"]
    source = f"https://github.com/improv-wifi/sdk-cpp/tree/v{version}"
    return section(f"Improv Wi-Fi SDK {version}（Apache-2.0）", source, license_files(folder))


def main() -> None:
    build_dir, idf_dir, output = (Path(arg) for arg in sys.argv[1:])
    esphome = importlib.metadata.distribution("esphome")
    esphome_license = next(f for f in esphome.files or [] if f.name == "LICENSE")
    idf_version = (idf_dir / "version.txt").read_text(encoding="utf-8").strip().removeprefix("v")
    versions = locked_versions(build_dir)

    sections = [
        "端末のファームウェアに入っている部品の利用条件\n\n"
        "ファームウェア全体は、GPLv3 の部品（ESPHome）を含むので、GPLv3 の条件で配ります。\n"
        "このアプリのために書いたソースとビルドの手順は、firmware-source フォルダにあります。\n"
        "ほかの部品は、手を加えずに使っています。使った版のソースは、それぞれの入手先にあります。\n"
        "ESP-IDF の無線の部品（esp_wifi/lib と esp_phy/lib）は、Espressif が Apache-2.0 の\n"
        "バイナリだけを公開しています。",
        section(
            f"ESPHome {esphome.version}（C++ の部分は GPLv3）",
            f"https://github.com/esphome/esphome/tree/{esphome.version}",
            [Path(str(esphome.locate_file(esphome_license)))],
        ),
        section(
            f"ESP-IDF {idf_version}（Apache-2.0 と、中に含む部品の利用条件）",
            f"https://github.com/espressif/esp-idf/tree/v{idf_version}",
            [idf_dir / "LICENSE", idf_dir / "docs/en/COPYRIGHT.rst"],
        ),
        improv_section(build_dir),
    ]
    for folder in sorted((build_dir / "managed_components").iterdir()):
        if folder.name not in SOURCES:
            raise SystemExit(f"利用条件を調べていない部品です: {folder.name}")
        version = versions[folder.name]
        sections.append(
            section(
                f"{folder.name.replace('__', '/')} {version}",
                SOURCES[folder.name].format(version=version),
                license_files(folder),
            )
        )
    sections.append(
        section(
            "Noto Sans JP（SIL Open Font License 1.1。数字と一部の文字を画像にして使用）",
            "https://fonts.google.com/noto/specimen/Noto+Sans+JP",
            [FONT_LICENSE],
        )
    )
    output.write_text("\n\n\n".join(sections) + "\n", encoding="utf-8", newline="\n")
    print(f"利用条件の一覧を書き出しました: {output}")


if __name__ == "__main__":
    main()
