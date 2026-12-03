"""Run the REST API for one device.

Usage (also ``modbus-bridge run``):
    python -m modbus_bridge.serve --device-host 192.0.2.10 --device-port 502 --unit 1
        --token-file PATH [--pics PROFILE.json] [--interval 5]
        [--quirks FILE_OR_DIR ...] [--quirk-off ID ...] [--user-quirks DIR]
        [--listen-host 127.0.0.1] [--listen-port 8080] [--device-id unit1]
        [--mqtt [--mqtt-host 192.0.2.20 ...] [--mqtt-prefix modbus_bridge]]
    python -m modbus_bridge.serve --devices DEVICES.json --token-file PATH [...]

``--devices`` names a JSON file of several devices (queue step Q5, see
``devices.py``). Devices at the same address share one Modbus connection and
one lock (rule 7).

The API token is read from a file, never from the command line, so it does not
show in the process list.

With ``--mqtt`` the MQTT publisher runs in the same process (queue step Q2),
one per device, with the broker options of ``modbus-bridge mqtt``. It is the
same publisher: it starts once the API is listening, reads it over the
loopback address, and is stopped (marking the device offline) before the API
closes. If one stops with an error, the whole process stops.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import socket
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from modbus_connection import ModbusTcpParams
from modbus_connection.tmodbus import ModbusConnection

from . import mqtt
from .api import create_app
from .devices import DevicesError, from_args
from .mqtt_broker import Broker, BrokerError, resolve
from .pics import PicsProfile
from .quirks import QuirkError, check_off, check_unique, load_sets
from .service import DeviceService
from .user_quirks import UserQuirkStore

_LOGGER = logging.getLogger(__name__)


class BridgeServer(uvicorn.Server):
    """uvicorn, plus ``work`` started once the API is listening and stopped before it closes.

    If ``work`` ends on its own, the server stops and ``failure`` says why.
    """

    def __init__(
        self, config: uvicorn.Config, work: Callable[[], Awaitable[None]] | None = None
    ) -> None:
        super().__init__(config)
        self._work = work
        self._task: asyncio.Future[None] | None = None
        self.failure: BaseException | None = None

    async def startup(self, sockets: list[socket.socket] | None = None) -> None:
        await super().startup(sockets)
        if self._work is not None and not self.should_exit:
            self._task = asyncio.ensure_future(self._work())
            self._task.add_done_callback(self._ended)

    def _ended(self, task: asyncio.Future[None]) -> None:
        if task.cancelled():
            return
        self.failure = task.exception() or RuntimeError("it ended")
        _LOGGER.error("The MQTT publisher stopped: %s; stopping the bridge", self.failure)
        self.should_exit = True

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        # First, so its event stream does not hold the API open.
        if self._task is not None and not self._task.done():
            self._task.cancel()
            await asyncio.wait([self._task])
        await super().shutdown(sockets)


def loopback_url(host: str, port: int) -> str:
    """The address the in-process publisher uses to reach the API."""
    host = {"0.0.0.0": "127.0.0.1", "": "127.0.0.1", "::": "::1"}.get(host, host)
    if ":" in host:
        host = f"[{host}]"
    return f"http://{host}:{port}"


def publisher_args(args: argparse.Namespace, device_ids: list[str]) -> argparse.Namespace:
    """The separate publisher's options, for the ones in this process."""
    return argparse.Namespace(
        api_url=loopback_url(args.listen_host, args.listen_port),
        token_file=args.token_file,
        device_id=device_ids,
        prefix=args.mqtt_prefix,
        **{name: getattr(args, name) for name in mqtt.BROKER_OPTIONS},
    )


async def check_mqtt(args: argparse.Namespace) -> Broker | None:
    """The broker for ``--mqtt``, checked before the API starts; ``None`` without it."""
    if not args.mqtt:
        given = [name for name in mqtt.BROKER_OPTIONS if getattr(args, name)]
        if given or args.mqtt_prefix != DEFAULT_PREFIX:
            raise BrokerError("The MQTT options need --mqtt")
        return None
    broker = await resolve(args)
    mqtt.read_token(args.token_file)
    return broker


def check_serials(services: dict[str, DeviceService], where: dict[str, str]) -> None:
    """Refuse two devices with one serial: Home Assistant would merge them into one."""
    seen: dict[str, str] = {}
    for device_id, service in services.items():
        serial = service.device.identity.serial if service.device else None
        if not serial:
            continue
        if serial in seen:
            message = (
                f"Devices {seen[serial]} ({where[seen[serial]]}) and {device_id} "
                f"({where[device_id]}) report the same serial {serial}; "
                "Home Assistant would merge them into one device"
            )
            _LOGGER.error(message)
            raise DevicesError(message)
        seen[serial] = device_id


def build(args: argparse.Namespace) -> FastAPI:
    tokens = [line.strip() for line in args.token_file.read_text().splitlines() if line.strip()]
    devices = from_args(args)
    quirk_sets = load_sets(args.quirks)
    connections: dict[tuple[str, int], ModbusConnection] = {}
    locks: dict[tuple[str, int], asyncio.Lock] = {}
    services: dict[str, DeviceService] = {}
    for device in devices:
        quirks_off = [*args.quirk_off, *device.quirk_off]
        check_off(quirk_sets, quirks_off)
        # Rule 7: one connection, and one lock, per Modbus server.
        if device.address not in connections:
            connections[device.address] = ModbusConnection(
                ModbusTcpParams(host=device.host, port=device.port), timeout=args.timeout
            )
            locks[device.address] = asyncio.Lock()
        user_store = None
        if args.user_quirks is not None:
            # Check the saved user quirks now, so a bad file stops start-up with a clear error.
            user_store = UserQuirkStore(args.user_quirks, device.id)
            user_set = user_store.load().quirk_set(device.id, "any")
            user_store.audit.load()
            check_unique([*quirk_sets, *([user_set] if user_set else [])])
        services[device.id] = DeviceService(
            device.id,
            connections[device.address].for_unit(device.unit),
            interval=args.interval,
            profile=PicsProfile.load(device.pics) if device.pics else None,
            quirk_sets=quirk_sets,
            quirks_off=quirks_off,
            user_store=user_store,
            poll_lock=locks[device.address],
        )
    where = {device.id: f"{device.host}:{device.port} unit {device.unit}" for device in devices}

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        opened: list[ModbusConnection] = []
        try:
            for (host, port), connection in connections.items():
                try:
                    await connection.connect()
                except Exception:
                    _LOGGER.error("Could not connect to %s:%s", host, port)
                    raise
                opened.append(connection)
            # Every device is set up before any polls, one after another.
            for device_id, service in services.items():
                try:
                    await service.setup()
                except Exception:
                    _LOGGER.error("Could not set up device %s (%s)", device_id, where[device_id])
                    raise
            check_serials(services, where)
            for service in services.values():
                service.start()
            yield
        finally:
            for service in services.values():
                await service.stop()
            for connection in opened:
                await connection.close()

    return create_app(services, tokens, lifespan=lifespan)


DEFAULT_PREFIX = "modbus_bridge"


def main(argv: list[str] | None = None, prog: str | None = None) -> int:
    parser = argparse.ArgumentParser(prog=prog, description=__doc__.splitlines()[0])
    parser.add_argument("--device-host", help="the device (or use --devices)")
    parser.add_argument("--device-port", type=int, help="default 502")
    parser.add_argument("--unit", type=int, help="default 1")
    parser.add_argument("--device-id", help="id used in API paths (default: unit<N>)")
    parser.add_argument("--devices", type=Path, metavar="FILE",
                        help="a JSON file of several devices, in place of the above")  # fmt: skip
    parser.add_argument("--timeout", type=float, default=5.0, help="Modbus request timeout")
    parser.add_argument("--pics", type=Path, help="a PICS profile from scripts/convert_pics.py")
    parser.add_argument("--interval", type=float, default=5.0, help="seconds between polls")
    parser.add_argument("--token-file", type=Path, required=True)
    parser.add_argument(
        "--quirks", type=Path, action="append", default=[],
        help="a quirk-set file, or a directory of them (repeatable)",
    )  # fmt: skip
    parser.add_argument(
        "--quirk-off", action="append", default=[], metavar="ID",
        help="switch off the quirk with this id (repeatable)",
    )  # fmt: skip
    parser.add_argument(
        "--user-quirks", type=Path, metavar="DIR",
        help="directory for the user's own quirks, one file per device (off if not given)",
    )  # fmt: skip
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=8080)
    parser.add_argument("--mqtt", action="store_true",
                        help="also run the MQTT publisher in this process")  # fmt: skip
    mqtt.add_broker_options(parser)
    parser.add_argument("--mqtt-prefix", default=DEFAULT_PREFIX)
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    try:
        broker = asyncio.run(check_mqtt(args))
        app = build(args)
    except (QuirkError, BrokerError, DevicesError, OSError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2
    work = None
    if broker is not None:
        options = publisher_args(args, [device.id for device in from_args(args)])

        def work() -> Awaitable[None]:
            return mqtt.run_devices(options, broker=broker)

    config = uvicorn.Config(app, host=args.listen_host, port=args.listen_port, log_level="info")
    server = BridgeServer(config, work)
    server.run()  # a failed start-up exits with code 3 (uvicorn)
    return 1 if server.failure is not None else 0


if __name__ == "__main__":
    sys.exit(main())
