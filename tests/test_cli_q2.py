"""Tests for queue step Q2: the ``modbus-bridge`` command and the publisher in the bridge process.

All values are made up."""

import asyncio
import socket
from contextlib import asynccontextmanager
from pathlib import Path

import httpx
import pytest
import uvicorn
from fastapi import FastAPI

from modbus_bridge import __version__, cli, mqtt, serve
from modbus_bridge.mqtt_publisher import IdentityError


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def token_file(tmp_path: Path, text: str = "tok-1\n") -> Path:
    path = tmp_path / "token"
    path.write_text(text)
    return path


# (1) the command


@pytest.mark.parametrize("command, target", [("run", serve), ("mqtt", mqtt)])
def test_command_reaches_its_code(monkeypatch, command, target) -> None:
    seen = []
    monkeypatch.setattr(target, "main", lambda argv, prog: seen.append((argv, prog)) or 7)
    assert cli.main([command, "--a", "b"]) == 7
    assert seen == [(["--a", "b"], f"modbus-bridge {command}")]


@pytest.mark.parametrize("argv", [["version"], ["--version"]])
def test_version(capsys, argv) -> None:
    assert cli.main(argv) == 0
    assert capsys.readouterr().out.strip() == f"modbus-bridge {__version__}"


def test_help_and_unknown(capsys) -> None:
    assert cli.main(["--help"]) == 0
    assert "modbus-bridge run" in capsys.readouterr().out
    assert cli.main(["serve"]) == 2
    assert "unknown command 'serve'" in capsys.readouterr().err
    assert cli.main([]) == 2


def test_subcommand_help_names_the_command(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.main(["run", "--help"])
    out = capsys.readouterr().out
    assert out.startswith("usage: modbus-bridge run") and "--mqtt-host" in out


# (2) the loopback address


@pytest.mark.parametrize(
    "host, url",
    [("127.0.0.1", "http://127.0.0.1:8080"), ("0.0.0.0", "http://127.0.0.1:8080"),
     ("::", "http://[::1]:8080"), ("::1", "http://[::1]:8080"),
     ("192.0.2.5", "http://192.0.2.5:8080")],
)  # fmt: skip
def test_loopback_url(host, url) -> None:
    assert serve.loopback_url(host, 8080) == url


# (3) the options are checked before the API starts


def run_args(tmp_path: Path, *extra: str) -> list[str]:
    return ["--device-host", "192.0.2.10", "--token-file", str(token_file(tmp_path)),
            "--listen-port", str(free_port()), *extra]  # fmt: skip


@pytest.fixture
def no_build(monkeypatch) -> None:
    def build(args):
        raise AssertionError("the API must not be built")

    monkeypatch.setattr(serve, "build", build)


@pytest.mark.parametrize(
    "extra", [["--mqtt-host", "192.0.2.20"], ["--mqtt-tls"], ["--mqtt-prefix", "other"]]
)
def test_broker_option_without_mqtt_is_refused(tmp_path, capsys, no_build, extra) -> None:
    assert serve.main(run_args(tmp_path, *extra)) == 2
    assert "need --mqtt" in capsys.readouterr().err


def test_bad_broker_settings_stop_start(tmp_path, capsys, no_build, monkeypatch) -> None:
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    assert serve.main(run_args(tmp_path, "--mqtt")) == 2
    assert "No MQTT broker" in capsys.readouterr().err
    missing = ["--mqtt", "--mqtt-host", "192.0.2.20", "--mqtt-username", "u",
               "--mqtt-password-file", str(tmp_path / "missing")]  # fmt: skip
    assert serve.main(run_args(tmp_path, *missing)) == 2
    assert "missing" in capsys.readouterr().err


def test_publisher_gets_the_bridge_options(tmp_path) -> None:
    import argparse

    ns = argparse.Namespace(listen_host="0.0.0.0", listen_port=8120, token_file=Path("t"),
                            mqtt_prefix="p", mqtt_host="192.0.2.20",
                            mqtt_port=None, mqtt_username=None, mqtt_password_file=None,
                            mqtt_tls=False, mqtt_ca_file=None)  # fmt: skip
    options = serve.publisher_args(ns, ["unit3"])
    assert (options.api_url, options.device_id, options.prefix, options.mqtt_host) == (
        "http://127.0.0.1:8120", ["unit3"], "p", "192.0.2.20")  # fmt: skip
    assert options.bridge_client_id.startswith("p_bridge_")  # #17, no --settings: per start
    ns.settings = tmp_path / "settings"
    saved = serve.publisher_args(ns, ["unit3"]).bridge_client_id
    assert (ns.settings / "mqtt-client-id").read_text().strip() == saved  # #17: kept


# (4) and (5) the publisher in the server


def tiny_app(events: list[str]) -> FastAPI:
    @asynccontextmanager
    async def lifespan(_app):
        yield
        events.append("api closed")

    app = FastAPI(lifespan=lifespan)

    @app.get("/ping")
    async def ping() -> dict:
        return {"ok": True}

    return app


def test_publisher_starts_after_api_and_stops_before_it(tmp_path) -> None:
    events: list[str] = []
    port = free_port()
    server: serve.BridgeServer

    async def work() -> None:
        try:
            async with httpx.AsyncClient() as http:
                response = await http.get(f"http://127.0.0.1:{port}/ping")
            events.append(f"api answered {response.status_code}")
            server.should_exit = True
            await asyncio.sleep(60)
        finally:
            events.append("publisher stopped")

    config = uvicorn.Config(tiny_app(events), host="127.0.0.1", port=port, log_level="warning")
    server = serve.BridgeServer(config, work)
    asyncio.run(server.serve())
    assert events == ["api answered 200", "publisher stopped", "api closed"]
    assert server.failure is None


def test_failed_publisher_stops_the_bridge_with_1(tmp_path, monkeypatch) -> None:
    events: list[str] = []
    monkeypatch.setattr(serve, "build", lambda args: tiny_app(events))

    async def failing(options, broker=None) -> None:
        assert options.api_url.startswith("http://127.0.0.1:")
        raise IdentityError("another serial")

    monkeypatch.setattr(mqtt, "run", failing)

    async def bridge(*args, **kwargs) -> None:
        await asyncio.sleep(60)

    monkeypatch.setattr(mqtt, "run_bridge_device", bridge)
    code = serve.main(run_args(tmp_path, "--mqtt", "--mqtt-host", "192.0.2.20"))
    assert code == 1
    assert events == ["api closed"]


def test_no_mqtt_runs_only_the_api(tmp_path, monkeypatch) -> None:
    started = []
    monkeypatch.setattr(serve, "build", lambda args: tiny_app([]))
    original = serve.BridgeServer.startup

    async def startup(self, sockets=None):
        await original(self, sockets)
        started.append(self._task)
        self.should_exit = True

    monkeypatch.setattr(serve.BridgeServer, "startup", startup)
    assert serve.main(run_args(tmp_path)) == 0
    assert started == [None]


# (6) the token


def test_first_token_of_several(tmp_path) -> None:
    assert mqtt.read_token(token_file(tmp_path, "\n tok-a \ntok-b\n")) == "tok-a"
    with pytest.raises(OSError, match="empty"):
        mqtt.read_token(token_file(tmp_path, "\n\n"))
