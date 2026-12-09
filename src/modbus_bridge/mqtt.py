"""Run the MQTT Discovery publisher: a client of the REST API (design D7, D8, D9).

Usage (also ``modbus-bridge mqtt``):
    python -m modbus_bridge.mqtt --api-url http://127.0.0.1:8080 --token-file PATH
        --device-id unit1 --mqtt-host 192.0.2.20 [--mqtt-port 1883] [--prefix modbus_bridge]
        [--mqtt-username NAME --mqtt-password-file PATH] [--mqtt-tls | --mqtt-ca-file PATH]

On HAOS, leave out ``--mqtt-host`` and the broker, its login and TLS come from
the Supervisor (queue step Q1). When Home Assistant starts it sends ``online``
on ``homeassistant/status``; every entity and state is then sent again.

It reads the device from the API, then follows the API's event stream: a
snapshot publishes every entity and state, each change publishes that
point's state, and each removal deletes that point's entity. After each
snapshot it also deletes this device's entities that the broker still keeps
but the snapshot no longer has (from changes made while it was not running).
A ``device`` event (new firmware or options) sends every entity config again
with the new device info. The device answer is read again on each reconnect
to the API. If the device reports another serial, the publisher stops.

Every stop marks the device offline in Home Assistant: Ctrl-C and SIGTERM
publish ``offline`` before disconnecting, and the broker's last will covers
a crash. A lost broker is retried like a lost API, from a fresh snapshot. If the stream
is lost, the device is marked offline in Home Assistant and the publisher
reconnects.
"""

from __future__ import annotations

import argparse
import asyncio
import contextlib
import contextvars
import json
import logging
import secrets
import signal
import sys
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import aiomqtt
import httpx

from . import bridge_device
from .mqtt_broker import Broker, BrokerError, resolve
from .mqtt_publisher import (
    HA_STATUS_TOPIC,
    OFFLINE,
    ONLINE,
    DiscoveryPublisher,
    Message,
    SseParser,
)

_LOGGER = logging.getLogger(__name__)
RETRY_SECONDS = 5.0
#: The API sends a keep-alive every 15 s, so a silent stream for this long is dead.
READ_TIMEOUT = 45.0
#: Reading back retained configs ends after this long without a message...
RETAINED_QUIET = 1.0
#: ...or after this long in all.
RETAINED_LIMIT = 10.0


@dataclass
class PublisherStatus:
    """One device's publisher, as the web page's MQTT section shows it (MB Settings, MQTT)."""

    device_id: str
    state: str = "starting"
    """starting, waiting for the device, connecting, connected, broker lost."""
    broker: str | None = None
    base: str | None = None
    connected_since: float | None = None
    last_publish: float | None = None
    messages: int = 0
    reconnects: int = 0
    last_error: str | None = None
    last_error_at: float | None = None

    def fail(self, state: str, err: Exception | str) -> None:
        self.state, self.last_error, self.last_error_at = state, str(err), time.time()
        self.connected_since = None

    def as_json(self) -> dict[str, Any]:
        return {
            "device": self.device_id, "state": self.state, "broker": self.broker,
            "base": self.base, "connected_since": self.connected_since,
            "last_publish": self.last_publish, "messages": self.messages,
            "reconnects": self.reconnects, "last_error": self.last_error,
            "last_error_at": self.last_error_at,
        }  # fmt: skip


#: Each device's publisher in this process (``serve --mqtt``); read by the API.
STATUS: dict[str, PublisherStatus] = {}
_current: contextvars.ContextVar[PublisherStatus | None] = contextvars.ContextVar(
    "mqtt_status", default=None
)


async def _publish(client: aiomqtt.Client, messages: Any) -> int:
    count = 0
    for message in messages:
        assert isinstance(message, Message)
        await client.publish(message.topic, message.payload, qos=1, retain=message.retain)
        count += 1
    status = _current.get()
    if status is not None and count:
        status.messages += count
        status.last_publish = time.time()
    return count


@dataclass
class Live:
    """What Home Assistant has been sent, to send it all again when HA restarts."""

    configured: dict[str, dict[str, Any]] = field(default_factory=dict)
    """The point each sent config was built from."""
    latest: dict[str, dict[str, Any]] = field(default_factory=dict)
    """The latest value of each point."""
    commands: bool = False
    """Whether Last Command's two sensors were sent (#51 part C)."""
    last_command: dict[str, Any] | None = None
    """The Last Command payload last sent."""

    def resend(self, publisher: DiscoveryPublisher) -> list[Message]:
        messages = [publisher.discovery(p) for p in self.configured.values()]
        if self.commands:
            messages.extend(publisher.command_configs())
        for point in self.latest.values():
            messages.extend(publisher.state(point))
        if self.commands and self.last_command is not None:
            messages.extend(publisher.command_state(self.last_command))
        if self.configured:
            messages.append(publisher.online())
        return messages


class Inbox:
    """The one reader of a client's messages.

    Home Assistant's status goes to ``on_ha_online``; everything else (the
    read-back of retained configs) is queued for ``read_retained``.
    """

    def __init__(self, client: aiomqtt.Client, on_ha_online: Callable[[], Awaitable[None]]) -> None:
        self.client = client
        self.on_ha_online = on_ha_online
        self.queue: asyncio.Queue[Any] = asyncio.Queue()

    async def run(self) -> None:
        async for message in self.client.messages:
            if str(message.topic) != HA_STATUS_TOPIC:
                self.queue.put_nowait(message)
                continue
            payload = message.payload
            text = payload.decode("utf-8", "replace") if isinstance(payload, bytes) else payload
            if text == ONLINE:
                _LOGGER.info("Home Assistant started; sending every entity again")
                try:
                    await self.on_ha_online()
                except aiomqtt.MqttError as err:
                    _LOGGER.warning("Could not send the entities again: %s", err)


async def read_retained(
    client: aiomqtt.Client,
    topic_filter: str,
    quiet: float | None = None,
    limit: float | None = None,
    inbox: Inbox | None = None,
) -> dict[str, str]:
    """The retained messages under ``topic_filter``, by topic.

    With an ``inbox``, messages are taken from its queue, as it is the client's
    only reader.
    """
    quiet = RETAINED_QUIET if quiet is None else quiet
    limit = RETAINED_LIMIT if limit is None else limit
    found: dict[str, str] = {}
    if inbox is not None:
        while not inbox.queue.empty():  # left over from an earlier read
            inbox.queue.get_nowait()
        next_message: Callable[[], Awaitable[Any]] = inbox.queue.get
    else:
        messages = aiter(client.messages)
        next_message = lambda: anext(messages)  # noqa: E731
    await client.subscribe(topic_filter, qos=1)
    try:
        async with asyncio.timeout(limit):
            while True:
                try:
                    message = await asyncio.wait_for(next_message(), quiet)
                except TimeoutError:
                    break
                payload = message.payload
                if message.retain and isinstance(payload, (bytes, bytearray)) and payload:
                    found[str(message.topic)] = payload.decode("utf-8", "replace")
    except TimeoutError:
        _LOGGER.warning("Read %d retained configs in %.0f s; there may be more", len(found), limit)
    finally:
        await client.unsubscribe(topic_filter)
    return found


async def remove_stale(
    client: aiomqtt.Client,
    publisher: DiscoveryPublisher,
    points: dict[str, Any],
    inbox: Inbox | None = None,
    commands: bool = False,
) -> int:
    """Delete this device's retained entities that ``points`` (and, with ``commands``,
    Last Command) no longer has."""
    retained = await read_retained(client, publisher.config_filter, inbox=inbox)
    stale = publisher.stale(retained, points, commands)
    for unique_id, messages in stale:
        await _publish(client, messages)
        _LOGGER.info("Removed stale entity %s from Home Assistant", unique_id)
    return len(stale)


def read_token(path: Path) -> str:
    """The first token in a token file; the API accepts any of its lines."""
    for line in path.read_text().splitlines():
        if line.strip():
            return line.strip()
    raise OSError(f"The token file {path} is empty")


async def fetch_detail(http: httpx.AsyncClient, base: str, device_id: str) -> dict[str, Any]:
    response = await http.get(f"{base}/api/v1/devices/{device_id}")
    response.raise_for_status()
    return response.json()


async def follow(
    client: aiomqtt.Client,
    http: httpx.AsyncClient,
    publisher: DiscoveryPublisher,
    base: str,
    device_id: str,
    live: Live | None = None,
    inbox: Inbox | None = None,
) -> None:
    """Publish from the event stream until it ends or fails."""
    live = Live() if live is None else live
    sent: dict[str, str] = {}
    """The discovery config last sent for each point, to send it again when it changes."""
    configured = live.configured
    """The point each sent config was built from, to build it again for new device info."""
    latest = live.latest
    parser = SseParser()
    url = f"{base}/api/v1/devices/{device_id}/events"
    async with http.stream("GET", url) as response:
        response.raise_for_status()
        async for line in response.aiter_lines():
            event = parser.feed(line)
            if event is None:
                continue
            data = json.loads(event.data)
            if event.event == "snapshot":
                points = data["points"]
                sent = {key: publisher.discovery(p).payload for key, p in points.items()}
                configured.clear()
                configured.update(points)
                latest.clear()
                latest.update(points)
                count = await _publish(client, publisher.snapshot(points))
                live.commands = bool(data.get("commands"))
                live.last_command = data.get("last_command")
                if live.commands:
                    command = live.last_command
                    count += await _publish(client, [
                        *publisher.command_configs(),
                        *(publisher.command_state(command) if command else []),
                    ])  # fmt: skip
                _LOGGER.info("Snapshot: %d points, %d messages", len(points), count)
                await remove_stale(client, publisher, points, inbox, live.commands)
            elif event.event == "change":
                messages = []
                # Without a value an enum point cannot be told from a number, so the
                # config of an unavailable point that is already known is left as it is.
                if data["key"] not in sent or data.get("value") is not None:
                    config = publisher.discovery(data)
                    if sent.get(data["key"]) != config.payload:
                        messages.append(config)
                        sent[data["key"]] = config.payload
                        configured[data["key"]] = data
                latest[data["key"]] = data
                await _publish(client, [*messages, *publisher.state(data)])
            elif event.event == "command":
                live.last_command = data
                if live.commands:
                    await _publish(client, publisher.command_state(data))
            elif event.event == "removed":
                sent.pop(data["key"], None)
                configured.pop(data["key"], None)
                latest.pop(data["key"], None)
                await _publish(client, publisher.remove(data["key"]))
                _LOGGER.info("Removed %s from Home Assistant", data["key"])
            elif event.event == "device":
                if publisher.update_identity(data["identity"]):
                    configs = [publisher.discovery(p) for p in configured.values()]
                    sent = {key: c.payload for key, c in zip(configured, configs, strict=True)}
                    await _publish(client, configs)
                    _LOGGER.info("Device info changed (firmware %s); %d configs sent again",
                                 data["identity"].get("version"), len(configs))  # fmt: skip


async def mark_offline(client: aiomqtt.Client, publisher: DiscoveryPublisher) -> None:
    """Publish the device offline; if the broker is gone, its last will does it."""
    try:
        async with asyncio.timeout(RETRY_SECONDS):
            await _publish(client, [publisher.offline()])
        _LOGGER.info("Device marked offline")
    except (aiomqtt.MqttError, TimeoutError) as err:
        _LOGGER.warning("Could not mark the device offline (%s); the last will covers it", err)


async def _follow_forever(
    client: aiomqtt.Client,
    http: httpx.AsyncClient,
    publisher: DiscoveryPublisher,
    args: Any,
    live: Live | None = None,
    inbox: Inbox | None = None,
) -> None:
    while True:
        try:
            # The device may have changed while the stream was down.
            detail = await fetch_detail(http, args.api_url, args.device_id)
            if publisher.update_identity(detail.get("identity") or {}):
                _LOGGER.info("Device info changed (firmware %s)",
                             (detail.get("identity") or {}).get("version"))  # fmt: skip
            await follow(client, http, publisher, args.api_url, args.device_id, live, inbox)
            _LOGGER.warning("Event stream ended")
        except httpx.HTTPError as err:
            _LOGGER.warning("Event stream lost: %s", err)
        await _publish(client, [publisher.offline()])
        _LOGGER.info("Device marked offline; reconnecting in %.0f s", RETRY_SECONDS)
        await asyncio.sleep(RETRY_SECONDS)


async def run(
    args: argparse.Namespace,
    connect: Callable[..., Any] = aiomqtt.Client,
    transport: httpx.AsyncBaseTransport | None = None,
    broker: Broker | None = None,
) -> None:
    """Publish until cancelled. ``connect``, ``transport`` and ``broker`` are for tests."""
    broker = await resolve(args) if broker is None else broker
    _LOGGER.info("MQTT broker: %s", broker.describe())
    status = STATUS[args.device_id] = PublisherStatus(args.device_id, broker=broker.describe())
    _current.set(status)
    headers = {}
    if args.token_file is not None:  # not needed with the bridge's Security off
        headers["Authorization"] = f"Bearer {read_token(args.token_file)}"
    timeout = httpx.Timeout(10.0, read=READ_TIMEOUT)
    async with httpx.AsyncClient(headers=headers, timeout=timeout, transport=transport) as http:
        told = False
        while True:
            try:
                detail = await fetch_detail(http, args.api_url, args.device_id)
            except httpx.HTTPError as err:
                _LOGGER.warning("API not reachable (%s); retrying", err)
                status.fail("waiting for the device", f"API not reachable: {err}")
                await asyncio.sleep(RETRY_SECONDS)
                continue
            if detail.get("ready") is True:
                break
            status.state = "waiting for the device"
            if not told:
                # Once: a device that is down may stay down for long (Q5b).
                why = detail.get("refused") or detail.get("last_error") or "no reason given"
                _LOGGER.warning("Device %s is not ready (%s); publishing it once it is",
                                args.device_id, why)  # fmt: skip
                told = True
            await asyncio.sleep(RETRY_SECONDS)
        if told:
            _LOGGER.info("Device %s is ready", args.device_id)
        publisher = DiscoveryPublisher(detail, prefix=args.prefix)
        status.base = publisher.base
        will = aiomqtt.Will(publisher.availability_topic, OFFLINE, qos=1, retain=True)
        while True:
            status.state = "connecting"
            try:
                async with connect(
                    **broker.connect_kwargs(),
                    identifier=f"{args.prefix}_{publisher.device_id}",
                    will=will,
                ) as client:
                    _LOGGER.info("Publishing %s to MQTT under %s", args.device_id, publisher.base)
                    status.state, status.connected_since = "connected", time.time()
                    live = Live()

                    async def send_again(client: Any = client, live: Live = live) -> None:
                        await _publish(client, live.resend(publisher))

                    inbox = Inbox(client, send_again)
                    listener = asyncio.ensure_future(inbox.run())
                    try:
                        await client.subscribe(HA_STATUS_TOPIC, qos=1)
                        await _follow_forever(client, http, publisher, args, live, inbox)
                    finally:
                        listener.cancel()
                        # Also on Ctrl-C and SIGTERM: a clean disconnect sends no last will.
                        await mark_offline(client, publisher)
            except aiomqtt.MqttError as err:
                _LOGGER.warning("MQTT broker lost or not reachable (%s); retrying in %.0f s",
                                err, RETRY_SECONDS)  # fmt: skip
                status.fail("broker lost", err)
                status.reconnects += 1
                await asyncio.sleep(RETRY_SECONDS)


CLIENT_ID_FILE = "mqtt-client-id"


def bridge_client_id(prefix: str, folder: Path | None) -> str:
    """The bridge device's MQTT client id, unique to this install (#17).

    A broker keeps one connection per client id, so ``{prefix}_bridge`` on every install
    made two bridges on one broker knock each other off. As FranklinWH Modbus Bridge
    ``publish/namespace.py`` ``ensure_client_id`` (#118): a random suffix, saved once
    (here in the settings folder, ``mqtt-client-id``); an id someone put there is kept.
    Without a settings folder a new one is chosen at each start.
    """
    path = None if folder is None else folder / CLIENT_ID_FILE
    if path is not None and path.exists():
        saved = path.read_text().strip()
        if saved:
            return saved
    new = f"{prefix}_bridge_{secrets.token_hex(4)}"
    if path is not None:
        folder.mkdir(parents=True, exist_ok=True)  # type: ignore[union-attr]
        path.write_text(new + "\n")
        _LOGGER.info("MQTT client id of the bridge device set to %s, saved in %s", new, path)
    else:
        _LOGGER.info("MQTT client id of the bridge device: %s (new at each start without "
                     "--settings)", new)  # fmt: skip
    return new


async def run_bridge_device(
    args: argparse.Namespace,
    connect: Callable[..., Any] = aiomqtt.Client,
    transport: httpx.AsyncBaseTransport | None = None,
    broker: Broker | None = None,
    every: float = bridge_device.HEARTBEAT_SECONDS,
) -> None:
    """The bridge's own HA device (``bridge_device``), on its own broker connection.

    The heartbeat is sent only after the API answers, so a hung bridge shows an old time.
    """
    broker = await resolve(args) if broker is None else broker
    identifier = getattr(args, "bridge_client_id", None) or bridge_client_id(args.prefix, None)
    headers = {}
    if args.token_file is not None:
        headers["Authorization"] = f"Bearer {read_token(args.token_file)}"
    async with httpx.AsyncClient(headers=headers, timeout=10.0, transport=transport) as http:
        while True:
            try:
                async with connect(**broker.connect_kwargs(), identifier=identifier) as client:
                    configs = bridge_device.discovery(args.prefix)
                    await _publish(client, configs)
                    await client.subscribe(HA_STATUS_TOPIC, qos=1)

                    async def resend(client: Any = client, configs: Any = configs) -> None:
                        await _publish(client, configs)

                    listener = asyncio.ensure_future(Inbox(client, resend).run())
                    try:
                        while True:
                            try:
                                response = await http.get(f"{args.api_url}/api/v1/devices")
                                response.raise_for_status()
                                await _publish(
                                    client, bridge_device.messages(args.prefix, response.json())
                                )
                            except httpx.HTTPError as err:
                                # No heartbeat: HA sees it age (the point of it).
                                _LOGGER.warning("Bridge heartbeat not sent: API: %s", err)
                            except aiomqtt.MqttError:
                                raise  # the broker: reconnect below
                            except Exception as err:  # a bad answer must not end the loop (#18)
                                _LOGGER.warning("Bridge heartbeat not sent: API answer: %s: %s",
                                                type(err).__name__, err)  # fmt: skip
                            await asyncio.sleep(every)
                    finally:
                        listener.cancel()
            except aiomqtt.MqttError as err:
                _LOGGER.warning("Bridge device: MQTT broker lost (%s); retrying in %.0f s",
                                err, RETRY_SECONDS)  # fmt: skip
                await asyncio.sleep(RETRY_SECONDS)


class PublisherError(RuntimeError):
    """One device's publisher stopped; ``__cause__`` says why."""


async def run_devices(
    args: argparse.Namespace,
    connect: Callable[..., Any] = aiomqtt.Client,
    transport: httpx.AsyncBaseTransport | None = None,
    broker: Broker | None = None,
) -> None:
    """One publisher per id in ``args.device_id``, each with its own broker connection.

    Each needs its own connection, as the broker's last will (``offline``)
    belongs to one connection. If one stops with an error, the others are
    stopped too (each marking its device offline), and the error is raised.
    """
    broker = await resolve(args) if broker is None else broker

    async def one(device_id: str) -> None:
        try:
            await run(argparse.Namespace(**{**vars(args), "device_id": device_id}),
                      connect, transport, broker)  # fmt: skip
        except Exception as err:
            raise PublisherError(f"device {device_id}: {err}") from err

    # The bridge's own HA device lives as long as the device publishers, no longer.
    bridge = None
    if getattr(args, "bridge_device", False):
        bridge = asyncio.ensure_future(run_bridge_device(args, connect, transport, broker))
        bridge.add_done_callback(_report_bridge_end)
    try:
        async with asyncio.TaskGroup() as group:
            for device_id in args.device_id:
                group.create_task(one(device_id), name=f"mqtt {device_id}")
    except ExceptionGroup as errors:
        raise errors.exceptions[0] from None
    finally:
        if bridge is not None:
            bridge.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await bridge


def _report_bridge_end(task: asyncio.Future[None]) -> None:
    """The bridge device stopping on its own is an error worth a line, never silent."""
    if not task.cancelled() and task.exception() is not None:
        _LOGGER.error("Bridge device stopped: %s", task.exception())


async def until_stopped(work: Awaitable[None]) -> None:
    """Run ``work``; SIGTERM stops it in the same orderly way as Ctrl-C."""
    task = asyncio.ensure_future(work)
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)
    try:
        await task
    except asyncio.CancelledError:
        if not task.cancelled():
            raise
        _LOGGER.info("Stopped")
    finally:
        loop.remove_signal_handler(signal.SIGTERM)


BROKER_OPTIONS = (
    "mqtt_host", "mqtt_port", "mqtt_username", "mqtt_password_file", "mqtt_tls", "mqtt_ca_file",
)  # fmt: skip


def add_broker_options(parser: argparse.ArgumentParser) -> None:
    """The broker options, shared by this publisher and ``modbus-bridge run --mqtt``."""
    parser.add_argument("--mqtt-host", help="the broker; leave out on HAOS to ask the Supervisor")
    parser.add_argument("--mqtt-port", type=int, help="default 1883, or 8883 with TLS")
    parser.add_argument("--mqtt-username")
    parser.add_argument("--mqtt-password-file", type=Path,
                        help="a file holding the password (first line)")  # fmt: skip
    parser.add_argument("--mqtt-tls", action="store_true",
                        help="use TLS, checked against the system's trusted CAs")  # fmt: skip
    parser.add_argument("--mqtt-ca-file", type=Path,
                        help="use TLS, checked against this CA")  # fmt: skip


LOG_LEVELS = ("debug", "info", "warning")


def add_log_option(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "--log-level", choices=LOG_LEVELS, default="info",
        help="info (default) gives a short log; debug adds every quirk with its source, "
        "the Modbus library's lines and each web request",
    )  # fmt: skip


def configure_logging(level: str) -> None:
    """The bridge's own lines at ``level``; the libraries' INFO lines only at debug."""
    logging.basicConfig(format="%(levelname)s %(name)s: %(message)s")
    logging.getLogger().setLevel(level.upper())
    for name in ("tmodbus", "pymodbus", "httpx", "aiomqtt"):
        logging.getLogger(name).setLevel(logging.DEBUG if level == "debug" else logging.WARNING)


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    parser = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    parser.add_argument("--api-url", required=True)
    parser.add_argument("--token-file", type=Path,
                        help="the API token; needed when the bridge has Security on")  # fmt: skip
    parser.add_argument("--device-id", required=True, action="append",
                        help="the device to publish (repeat for several)")  # fmt: skip
    add_broker_options(parser)
    parser.add_argument("--prefix", default="modbus_bridge")
    add_log_option(parser)
    parser.add_argument("--no-bridge-device", dest="bridge_device", action="store_false",
                        help="no bridge HA device (heartbeat, problem)")  # fmt: skip
    args = parser.parse_args(argv)
    configure_logging(args.log_level)
    try:
        asyncio.run(until_stopped(run_devices(args)))
    except (PublisherError, BrokerError, OSError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
