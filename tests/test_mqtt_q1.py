"""Tests for queue step Q1: MQTT login, TLS, the HAOS Supervisor, HA restarts and origin.

All values are made up."""

import argparse
import asyncio
import json
import logging
import ssl
from pathlib import Path

import httpx
import pytest
from test_mqtt_publisher import DETAIL, point
from test_publisher_lifecycle import AVAILABILITY, Broker, args
from test_removed import FakeMessage, FakeMqtt

from modbus_bridge import mqtt
from modbus_bridge.mqtt_broker import SUPERVISOR_URL, BrokerError, resolve
from modbus_bridge.mqtt_publisher import HA_STATUS_TOPIC, ORIGIN, DiscoveryPublisher

PUBLISHER = DiscoveryPublisher(DETAIL)
PASSWORD = "pw-not-secret-42"
SUPERVISOR = {"host": "core-mosquitto", "port": 1883, "ssl": False, "protocol": "3.1.1",
              "username": "addons", "password": PASSWORD}  # fmt: skip


@pytest.fixture(autouse=True)
def fast_retry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(mqtt, "RETRY_SECONDS", 0.05)


def options(tmp_path: Path, **given) -> argparse.Namespace:
    ns = args(tmp_path)
    for key, value in given.items():
        setattr(ns, key, value)
    return ns


def password_file(tmp_path: Path) -> Path:
    path = tmp_path / "mqtt-password"
    path.write_text(PASSWORD + "\n")
    return path


def supervisor(answer: httpx.Response | Exception) -> httpx.MockTransport:
    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == SUPERVISOR_URL
        assert request.headers["Authorization"] == "Bearer sv-token"
        if isinstance(answer, Exception):
            raise answer
        return answer

    return httpx.MockTransport(handle)


def resolved(ns: argparse.Namespace, environ=None, transport=None):
    return asyncio.run(resolve(ns, environ or {}, transport))


# (1) the options


def test_plain_broker_as_before(tmp_path: Path) -> None:
    broker = resolved(options(tmp_path))
    kwargs = broker.connect_kwargs()
    assert (kwargs["hostname"], kwargs["port"]) == ("192.0.2.20", 1883)
    assert kwargs["username"] is kwargs["password"] is kwargs["tls_context"] is None


def test_login_from_a_file(tmp_path: Path) -> None:
    ns = options(tmp_path, mqtt_username="bridge", mqtt_password_file=password_file(tmp_path))
    kwargs = resolved(ns).connect_kwargs()
    assert (kwargs["username"], kwargs["password"]) == ("bridge", PASSWORD)


def test_tls_checks_certificate_and_host_and_defaults_to_8883(tmp_path: Path) -> None:
    broker = resolved(options(tmp_path, mqtt_port=None, mqtt_tls=True))
    context = broker.connect_kwargs()["tls_context"]
    assert isinstance(context, ssl.SSLContext)
    assert context.verify_mode == ssl.CERT_REQUIRED and context.check_hostname
    assert broker.port == 8883


def test_ca_file_turns_tls_on(tmp_path: Path) -> None:
    ca = Path(__file__).parent / "data" / "test-ca.pem"
    broker = resolved(options(tmp_path, mqtt_port=8885, mqtt_ca_file=ca))
    assert broker.tls and broker.port == 8885
    assert broker.connect_kwargs()["tls_context"].verify_mode == ssl.CERT_REQUIRED


def test_given_port_is_kept_with_tls(tmp_path: Path) -> None:
    assert resolved(options(tmp_path, mqtt_port=1883, mqtt_tls=True)).port == 1883


# (2) half a login


@pytest.mark.parametrize("half", [{"mqtt_username": "bridge"}, {"mqtt_password_file": "pw"}])
def test_half_a_login_is_refused(tmp_path: Path, half: dict) -> None:
    with pytest.raises(BrokerError, match="together"):
        resolved(options(tmp_path, **half))


def test_empty_password_file_is_refused(tmp_path: Path) -> None:
    empty = tmp_path / "empty"
    empty.write_text("")
    with pytest.raises(BrokerError, match="empty"):
        resolved(options(tmp_path, mqtt_username="bridge", mqtt_password_file=empty))


# (3) and (4) the Supervisor


def test_supervisor_used_when_no_host(tmp_path: Path) -> None:
    ns = options(tmp_path, mqtt_host=None, mqtt_port=None)
    answer = httpx.Response(200, json={"result": "ok", "data": SUPERVISOR})
    broker = resolved(ns, {"SUPERVISOR_TOKEN": "sv-token"}, supervisor(answer))
    assert (broker.host, broker.port, broker.username, broker.password, broker.tls) == (
        "core-mosquitto", 1883, "addons", PASSWORD, False)  # fmt: skip
    assert "Supervisor" in broker.source


def test_supervisor_ssl_turns_tls_on(tmp_path: Path) -> None:
    ns = options(tmp_path, mqtt_host=None, mqtt_port=None)
    answer = httpx.Response(200, json={"data": SUPERVISOR | {"ssl": True, "port": 8883}})
    broker = resolved(ns, {"SUPERVISOR_TOKEN": "sv-token"}, supervisor(answer))
    assert broker.tls and broker.connect_kwargs()["tls_context"] is not None


def test_given_host_wins_over_supervisor(tmp_path: Path) -> None:
    def never(request: httpx.Request) -> httpx.Response:
        raise AssertionError("the Supervisor must not be asked")

    broker = resolved(options(tmp_path), {"SUPERVISOR_TOKEN": "sv-token"},
                      httpx.MockTransport(never))  # fmt: skip
    assert broker.host == "192.0.2.20" and broker.source == "options"


def test_no_host_and_no_supervisor_stops(tmp_path: Path) -> None:
    with pytest.raises(BrokerError, match="give --mqtt-host"):
        resolved(options(tmp_path, mqtt_host=None, mqtt_port=None))


@pytest.mark.parametrize(
    "answer",
    [httpx.Response(400, json={"result": "error"}), httpx.ConnectError("no route"),
     httpx.Response(200, json={"data": {}})],
)  # fmt: skip
def test_supervisor_without_broker_stops(tmp_path: Path, answer) -> None:
    ns = options(tmp_path, mqtt_host=None, mqtt_port=None)
    with pytest.raises(BrokerError):
        resolved(ns, {"SUPERVISOR_TOKEN": "sv-token"}, supervisor(answer))


def test_cli_reports_broker_error(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    (tmp_path / "token").write_text("t")
    code = mqtt.main(["--api-url", "http://api.invalid", "--token-file", str(tmp_path / "token"),
                      "--device-id", "unit1"])  # fmt: skip
    assert code == 1
    assert "No MQTT broker" in capsys.readouterr().err


# (5) the password is never logged


def test_password_not_logged(tmp_path: Path, caplog) -> None:
    ns = options(tmp_path, mqtt_username="bridge", mqtt_password_file=password_file(tmp_path))
    broker = resolved(ns)
    assert PASSWORD not in broker.describe() and PASSWORD not in repr(broker)
    fake = Broker()

    async def drive() -> None:
        task = asyncio.create_task(mqtt.run(ns, fake, api(), broker))
        await fake.online(1)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task

    with caplog.at_level(logging.DEBUG):
        asyncio.run(drive())
    assert "as 'bridge'" in caplog.text
    assert PASSWORD not in caplog.text


# (6) and (7) Home Assistant restarts


def api(extra: list[str] = ()) -> httpx.MockTransport:
    snapshot = json.dumps({"points": {"label.a": point("label.a", 1)}})

    def answer(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/events"):

            async def body():
                yield f"event: snapshot\nid: 1\ndata: {snapshot}\n\n".encode()
                for n, data in enumerate(extra, start=2):
                    yield f"event: change\nid: {n}\ndata: {data}\n\n".encode()
                await asyncio.sleep(60)

            return httpx.Response(200, content=body())
        return httpx.Response(200, json=DETAIL)

    return httpx.MockTransport(answer)


async def settle(client: FakeMqtt, count: int) -> None:
    """Give the publisher time to send ``count`` messages."""
    await asyncio.sleep(0.3)
    assert len(client.sent) >= count


def ha_status(client: FakeMqtt, payload: str) -> None:
    client._queue.put_nowait(FakeMessage(HA_STATUS_TOPIC, payload.encode(), retain=False))


def resend_case(tmp_path: Path, status: str) -> list[tuple[str, str]]:
    fake = Broker()
    changed = json.dumps(point("label.a", 2))

    async def drive() -> list[tuple[str, str]]:
        task = asyncio.create_task(mqtt.run(args(tmp_path), fake, api([changed])))
        await fake.online(1)
        client = fake.clients[0]
        await settle(client, 6)  # snapshot (config, state, available, online) + change
        assert HA_STATUS_TOPIC in client.subscribed
        before = len(client.sent)
        ha_status(client, status)
        await asyncio.sleep(0.2)
        after = client.sent[before:]
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        return after

    return asyncio.run(drive())


def test_ha_online_sends_everything_again_with_latest_values(tmp_path: Path) -> None:
    again = resend_case(tmp_path, "online")
    config = PUBLISHER.discovery(point("label.a", 2))
    state_topic = json.loads(config.payload)["state_topic"]
    assert (config.topic, config.payload) in again
    assert (state_topic, "2") in again
    assert again[-1] == (AVAILABILITY, "online")


def test_ha_offline_sends_nothing(tmp_path: Path) -> None:
    assert resend_case(tmp_path, "offline") == []


def test_read_retained_through_the_inbox_skips_ha_status() -> None:
    client = FakeMqtt({PUBLISHER.discovery(point("label.a", 1)).topic: "{}"})
    resent = []

    async def on_online() -> None:
        resent.append(True)

    async def drive() -> dict[str, str]:
        inbox = mqtt.Inbox(client, on_online)
        listener = asyncio.ensure_future(inbox.run())
        ha_status(client, "online")
        found = await mqtt.read_retained(client, PUBLISHER.config_filter, 0.1, 2, inbox)
        listener.cancel()
        return found

    found = asyncio.run(drive())
    assert list(found) == [PUBLISHER.discovery(point("label.a", 1)).topic]
    assert resent == [True]
    assert PUBLISHER.config_filter not in client.subscribed  # unsubscribed again


# (8) origin


def test_every_config_has_origin() -> None:
    config = json.loads(PUBLISHER.discovery(point("label.a", 1)).payload)
    assert config["origin"] == ORIGIN
    assert ORIGIN["name"] == "Modbus Connection Bridge"
    assert ORIGIN["support_url"] == "https://github.com/david2069/modbus-bridge"
    assert ORIGIN.get("sw_version")  # installed in the test environment
