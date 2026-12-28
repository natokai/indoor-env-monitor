"""配布用のフォルダの「起動」（DSN-0134）のテスト。ブラウザは開かず、開こうとしたものだけを記録する。"""

from __future__ import annotations

import asyncio
import socket
import threading
from collections.abc import Iterator
from contextlib import contextmanager

import pytest
import uvicorn
from fastapi import FastAPI

from co2_monitor import launcher
from tests.factories import make_settings


@pytest.fixture
def opened(monkeypatch: pytest.MonkeyPatch) -> list[tuple[str, str]]:
    calls: list[tuple[str, str]] = []
    monkeypatch.setattr("os.startfile", lambda url: calls.append(("startfile", url)))
    monkeypatch.setattr("webbrowser.open", lambda url: calls.append(("default", url)))
    return calls


class SignalingServer(uvicorn.Server):
    """待ち受けを始めたら、ready で知らせるサーバー。"""

    def __init__(self, app: FastAPI) -> None:
        super().__init__(uvicorn.Config(app, host="127.0.0.1", port=0, log_config=None))
        self.ready = threading.Event()

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        self.ready.set()

    @property
    def port(self) -> int:
        port: int = self.servers[0].sockets[0].getsockname()[1]
        return port


@contextmanager
def running(app: FastAPI) -> Iterator[int]:
    """app を空いているポートで動かす。"""
    server = SignalingServer(app)
    thread = threading.Thread(target=lambda: asyncio.run(server.serve()))
    thread.start()
    try:
        assert server.ready.wait(5)
        yield server.port
    finally:
        server.should_exit = True
        thread.join(5)


def monitor(device_paired: bool) -> FastAPI:
    app = FastAPI()
    app.get("/api/settings")(lambda: {"device_paired": device_paired})
    return app


def run_main(monkeypatch: pytest.MonkeyPatch, port: int) -> None:
    monkeypatch.setattr(launcher, "configure_logging", lambda **_: None)
    monkeypatch.setattr(launcher, "load_settings", lambda: make_settings(server_port=port))
    launcher.main()


@pytest.mark.parametrize(
    ("paired", "expected"),
    [
        (True, ("default", "http://localhost:{port}/")),
        (False, ("startfile", "microsoft-edge:http://localhost:{port}/")),
    ],
)
def test_opens_the_page_of_the_running_app(
    monkeypatch: pytest.MonkeyPatch,
    opened: list[tuple[str, str]],
    paired: bool,
    expected: tuple[str, str],
) -> None:
    with running(monitor(paired)) as port:
        run_main(monkeypatch, port)

    assert opened == [(expected[0], expected[1].format(port=port))]


def test_another_app_on_the_port_is_reported(
    monkeypatch: pytest.MonkeyPatch,
    opened: list[tuple[str, str]],
    capsys: pytest.CaptureFixture[str],
) -> None:
    with running(FastAPI()) as port, pytest.raises(SystemExit):
        run_main(monkeypatch, port)

    assert f"ポート {port}" in capsys.readouterr().out
    assert opened == []


def test_the_default_browser_is_used_without_edge(
    monkeypatch: pytest.MonkeyPatch, opened: list[tuple[str, str]]
) -> None:
    def no_edge(url: str) -> None:
        raise OSError("no application is associated")

    monkeypatch.setattr("os.startfile", no_edge)

    launcher.open_page("http://localhost:8000/", device_paired=False)

    assert opened == [("default", "http://localhost:8000/")]


def test_opens_the_page_after_it_started(monkeypatch: pytest.MonkeyPatch) -> None:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    config = uvicorn.Config(monitor(False), host="127.0.0.1", port=port, log_config=None)
    server = launcher.LauncherServer(config, f"http://localhost:{port}/")
    opened: list[str] = []

    def open_and_stop(url: str) -> None:
        opened.append(url)
        server.should_exit = True

    monkeypatch.setattr("os.startfile", open_and_stop)

    asyncio.run(asyncio.wait_for(server.serve(), timeout=10))

    # 自分に問い合わせて、準備がまだだと分かっている
    assert opened == [f"microsoft-edge:http://localhost:{port}/"]
