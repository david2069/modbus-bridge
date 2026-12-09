"""Tests for the Security switch, as in franklinwh-direct-connect-bridge. Values are made up."""

import argparse
import logging
from pathlib import Path

import httpx
import pytest
from fastapi.testclient import TestClient
from test_api import AUTH, TOKEN
from test_writes_q6a import make

from modbus_bridge import mqtt, security, serve
from modbus_bridge.api import create_app
from modbus_bridge.control_log import ControlLog
from modbus_bridge.mqtt_broker import Broker
from modbus_bridge.security import Security, SecurityError, is_trusted, resolve

DEVICES = "/api/v1/devices"


def app_with(service, sec: Security, client_host: str = "127.0.0.1") -> TestClient:
    return TestClient(create_app({"unit1": service}, sec.tokens, security=sec),
                      client=(client_host, 50000))  # fmt: skip


# (1) the default is off: no token needed from a trusted network


def test_default_is_off(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("SECURITY", raising=False)
    sec = resolve(None, [])
    assert (sec.on, sec.source) == (False, "default")
    service, _, _, _ = make(tmp_path)
    client = app_with(service, sec)
    assert client.get(DEVICES).status_code == 200
    assert client.get("/api/v1/devices/unit1/points").status_code == 200
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("host", ["127.0.0.1", "10.1.2.3", "172.20.0.5", "192.168.1.9", "::1",
                                  "fe80::1", "fd00::5"])  # fmt: skip
def test_trusted_networks(host: str) -> None:
    assert is_trusted(host)


@pytest.mark.parametrize("host", ["203.0.113.5", "8.8.8.8", "172.32.0.1", "2001:db8::1", "", None,
                                  "not-an-address"])  # fmt: skip
def test_not_trusted(host) -> None:
    assert not is_trusted(host)


# (2) off, from another network: 403; health still answers; logged once per 10 minutes


def test_off_refuses_other_networks(tmp_path: Path, caplog) -> None:
    service, _, _, _ = make(tmp_path)
    sec = Security(False, "default")
    client = app_with(service, sec, client_host="203.0.113.5")
    with caplog.at_level(logging.WARNING, logger="modbus_bridge.security"):
        first = client.get(DEVICES)
        client.get(DEVICES)
    assert first.status_code == 403 and "Not a trusted network" in first.json()["detail"]
    assert client.get("/api/v1/health").status_code == 200
    assert caplog.text.count("refused") == 1
    sec.log_refused("203.0.113.5", "/x", now=10**12)  # ten minutes later: logged again
    assert caplog.text.count("refused") == 2


# (3) on: the token is needed


def test_on_needs_the_token(tmp_path: Path) -> None:
    service, _, _, _ = make(tmp_path)
    client = app_with(service, Security(True, "--security", [TOKEN]))
    assert client.get(DEVICES).status_code == 401
    assert client.get(DEVICES, headers=AUTH).status_code == 200
    assert client.get("/api/v1/health").status_code == 200
    assert client.get("/ui").status_code == 200  # the page itself holds no data


def test_on_trusts_no_network_without_the_token(tmp_path: Path) -> None:
    service, _, _, _ = make(tmp_path)
    client = app_with(service, Security(True, "--security", [TOKEN]), client_host="203.0.113.5")
    assert client.get(DEVICES).status_code == 401
    assert client.get(DEVICES, headers=AUTH).status_code == 200


# (4) the option and the variable


def test_option_variable_and_errors(monkeypatch) -> None:
    monkeypatch.setenv("SECURITY", "on")
    assert resolve(None, [TOKEN]).source == "SECURITY"
    assert resolve("off", [TOKEN]).on is False  # the option wins
    with pytest.raises(SecurityError, match="--token-file is needed"):
        resolve(None, [])
    monkeypatch.setenv("SECURITY", "maybe")
    with pytest.raises(SecurityError, match="on or off"):
        resolve(None, [])


def test_on_without_token_file_exits_2(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("SECURITY", raising=False)
    assert serve.main(["--device-host", "192.0.2.10", "--security", "on"]) == 2
    assert "Security is on (--security), so --token-file is needed" in capsys.readouterr().err


def test_start_log_says_security(tmp_path: Path, monkeypatch, caplog) -> None:
    from test_devices_q5 import FakeConnection, build_args

    monkeypatch.setattr(serve, "ModbusConnection", FakeConnection)
    monkeypatch.delenv("SECURITY", raising=False)
    args = build_args(tmp_path, [{"id": "a", "host": "192.0.2.10"}])
    args.token_file = None
    with caplog.at_level(logging.INFO, logger="modbus_bridge.serve"):
        serve.build(args)
    assert "Security: off (default): no sign-in; only the trusted networks" in caplog.text


# (5) who is logged with Security off


def test_who_without_sign_in(tmp_path: Path) -> None:
    service, _, _, folder = make(tmp_path)
    client = app_with(service, Security(False, "default"))
    client.post("/api/v1/devices/unit1/command", json={"slug": "704.WMaxLimPct", "value": 70})
    [refused] = ControlLog(folder, "unit1").entries()  # writes are off by default
    assert refused["who"] == "no sign-in (127.0.0.1)"


# (6) the publisher sends no header without a token


def test_publisher_without_token(tmp_path: Path) -> None:
    import asyncio

    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request.headers.get("authorization"))
        return httpx.Response(500)

    args = argparse.Namespace(api_url="http://127.0.0.1:8080", token_file=None, device_id="unit1",
                              prefix="modbus_bridge")  # fmt: skip

    async def go():
        task = asyncio.create_task(mqtt.run(args, transport=httpx.MockTransport(handler),
                                            broker=Broker("127.0.0.1", 1883)))  # fmt: skip
        for _ in range(50):
            await asyncio.sleep(0.01)
            if seen:
                break
        task.cancel()

    asyncio.run(go())
    assert seen and seen[0] is None


def test_security_module_has_direct_connects_list() -> None:
    assert security.PRIVATE == ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8",
                                "fc00::/7", "fe80::/10", "::1/128"]  # fmt: skip
