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
one lock (rule 7). A device that cannot be read at start does not stop the
others: it is set up again every 30 s until it can be (queue step Q5b).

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
from modbus_connection import ModbusConnectionError, ModbusError, ModbusTcpParams
from modbus_connection.model.sunspec import SunSpecError
from modbus_connection.tmodbus import ModbusConnection

from . import envopts, logbuffer, mqtt
from .api import create_app
from .devices import DevicesError, from_args
from .logstore import LogStore
from .mqtt_broker import Broker, BrokerError, resolve
from .mqtt_publisher import DISCOVERY_PREFIX
from .pics import PicsProfile
from .quirks import BASELINE_SET, QuirkError, check_off, check_unique, load_sets
from .security import CHOICES, SecurityError
from .security import resolve as resolve_security
from .service import DeviceService
from .user_quirks import UserQuirkStore
from .writes import WriteSetError, load_write_set, resolve_access

_LOGGER = logging.getLogger(__name__)

#: Seconds between set-up tries of a device that could not be read (Q5b).
SETUP_RETRY_SECONDS = 30.0
#: Errors that mean the device cannot be read now, so its set-up is tried again.
#: Anything else is a set-up mistake: it stops the bridge at start.
NOT_READABLE = (ModbusError, SunSpecError, OSError)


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
        if not self.should_exit:
            _LOGGER.info("Web page: http://%s:%d/ui", self.config.host, self.config.port)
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
        bridge_device=True,
        bridge_client_id=mqtt.bridge_client_id(args.mqtt_prefix, getattr(args, "settings", None)),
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
    if args.token_file is not None:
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


def serial_taken(
    service: DeviceService, services: dict[str, DeviceService], where: dict[str, str]
) -> str | None:
    """Why a device set up late is refused: a ready device already has its serial."""
    assert service.device is not None
    serial = service.device.identity.serial
    for device_id, other in services.items():
        if other is service or not other.ready or other.device is None:
            continue
        if serial and other.device.identity.serial == serial:
            return (
                f"it reports the same serial {serial} as device {device_id} "
                f"({where[device_id]}); Home Assistant would merge them into one device. "
                "It is not read until the bridge is restarted"
            )
    return None


async def retry_setup(
    service: DeviceService, services: dict[str, DeviceService], where: dict[str, str]
) -> None:
    """Set up a device that could not be read at start, every ``SETUP_RETRY_SECONDS``,
    for as long as the bridge runs; then check its serial and start it."""
    device_id = service.device_id
    tries = 1
    while True:
        await service.wait_retry(SETUP_RETRY_SECONDS)
        if service.pause is not None and not service.end_pause_if_due():
            service.setup_error = service.paused_text()  # not tried while paused (Q7a)
            continue
        tries += 1
        try:
            await service.setup()
            break
        except NOT_READABLE as err:
            service.setup_error = _why(err)
            _LOGGER.debug("Device %s (%s) still not readable: %s",
                          device_id, where[device_id], service.setup_error)  # fmt: skip
        except Exception as err:
            service.setup_error = f"{_why(err)}; not tried again until the bridge is restarted"
            _LOGGER.error("Device %s (%s) could not be set up: %s",
                          device_id, where[device_id], service.setup_error)  # fmt: skip
            return
    refused = serial_taken(service, services, where)
    if refused is not None:
        service.refused = refused
        service.setup_error = None
        await service.poll_once()  # its first poll's values are marked unavailable
        _LOGGER.error("Device %s (%s) refused: %s", device_id, where[device_id], refused)
        return
    service.start()
    _LOGGER.info("Device %s (%s) set up after %d tries", device_id, where[device_id], tries)


def _why(err: BaseException) -> str:
    text = f"{type(err).__name__}: {err}"
    if isinstance(err, ModbusConnectionError):
        text += (
            " (check the address and port with `ping` and `nc -vz <address> <port>`, that "
            "Modbus TCP is turned on in the device, and that no other Modbus client is connected)"
        )
    return text


def read_tokens(path: Path | None) -> list[str]:
    if path is None:
        return []
    tokens = [line.strip() for line in path.read_text().splitlines() if line.strip()]
    if not tokens:
        raise OSError(f"The token file {path} is empty")
    return tokens


def build(args: argparse.Namespace) -> FastAPI:
    tokens = read_tokens(args.token_file)
    security = resolve_security(getattr(args, "security", None), tokens)
    _LOGGER.info("%s", security.describe())
    devices = from_args(args)
    # The baseline set (design L1) always applies; --quirk-off switches its rules off.
    quirk_sets = load_sets([BASELINE_SET, *args.quirks])
    write_set = load_write_set()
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
            write_set=write_set,
            write_access=(access := resolve_access(device.id, args.allow_writes, args.settings)),
        )
        _LOGGER.info("Writes for %s: %s", device.id, access.source)
        services[device.id].where = {"host": device.host, "port": device.port, "unit": device.unit}
    where = {device.id: f"{device.host}:{device.port} unit {device.unit}" for device in devices}

    address = {device.id: device.address for device in devices}
    for service in services.values():
        # Devices at one address share the connection, so a pause covers them all (Q7a).
        service.peers = [services[d] for d in services if address[d] == address[service.device_id]]
        service.load_pause()

    @asynccontextmanager
    async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
        retries: list[asyncio.Task[None]] = []
        try:
            down: dict[tuple[str, int], str] = {}
            paused = {address[d] for d, service in services.items() if service.pause is not None}
            for (host, port), connection in connections.items():
                if (host, port) in paused:
                    continue  # not even connected while paused (Q7a)
                try:
                    await connection.connect()
                except NOT_READABLE as err:
                    down[(host, port)] = _why(err)
            # Every device is set up before any polls, one after another. One that
            # cannot be read is served later; the others are served now (Q5b).
            waiting: list[DeviceService] = []
            for device_id, service in services.items():
                try:
                    if address[device_id] in paused:
                        service.setup_error = service.paused_text()
                        _LOGGER.warning(
                            "Device %s (%s) is %s: not connected until then",
                            device_id, where[device_id], service.setup_error,
                        )  # fmt: skip
                        waiting.append(service)
                        continue
                    if address[device_id] in down:
                        service.setup_error = down[address[device_id]]
                    else:
                        await service.setup()
                        continue
                except NOT_READABLE as err:
                    service.setup_error = _why(err)
                except Exception:
                    _LOGGER.error("Could not set up device %s (%s)", device_id, where[device_id])
                    raise
                _LOGGER.warning(
                    "Device %s (%s) cannot be read: %s; the bridge carries on and tries it "
                    "again every %.0f s", device_id, where[device_id], service.setup_error,
                    SETUP_RETRY_SECONDS,
                )  # fmt: skip
                waiting.append(service)
            check_serials({k: v for k, v in services.items() if v.poller is not None}, where)
            for service in services.values():
                if service.poller is not None:
                    service.start()
            retries = [
                asyncio.create_task(
                    retry_setup(service, services, where), name=f"set up {service.device_id}"
                )
                for service in waiting
            ]
            yield
        finally:
            for task in retries:
                task.cancel()
            await asyncio.gather(*retries, return_exceptions=True)
            for service in services.values():
                await service.stop()
            for connection in connections.values():
                await connection.close()

    return create_app(services, tokens, lifespan=lifespan, security=security)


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
    parser.add_argument(
        "--token-file", type=Path,
        help="API tokens, one per line; needed with Security on",
    )  # fmt: skip
    parser.add_argument(
        "--security", choices=CHOICES,
        help="on: the API token is needed; off (default): no sign-in, trusted networks "
        "only. Wins over SECURITY in the environment",
    )  # fmt: skip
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
    parser.add_argument(
        "--settings", type=Path, metavar="DIR",
        help="folder for settings saved from the web page and the control log of writes",
    )  # fmt: skip
    parser.add_argument(
        "--allow-writes", action="store_true",
        help="allow writes to every device (needs --settings); a setting saved on the "
        "web page takes precedence",
    )  # fmt: skip
    parser.add_argument("--listen-host", default="127.0.0.1")
    parser.add_argument("--listen-port", type=int, default=8080)
    parser.add_argument("--mqtt", action="store_true",
                        help="also run the MQTT publisher in this process")  # fmt: skip
    mqtt.add_broker_options(parser)
    parser.add_argument("--mqtt-prefix", default=DEFAULT_PREFIX)
    mqtt.add_log_option(parser)
    args, from_env = envopts.parse(parser, argv, skip=("SECURITY",))  # SECURITY: security.py
    mqtt.configure_logging(args.log_level)
    log_buffer = logbuffer.install(logging.getLogger().level)  # the web page's Logs tab
    if from_env:
        _LOGGER.info("Settings from the environment: %s", ", ".join(from_env))
    try:
        broker = asyncio.run(check_mqtt(args))
        app = build(args)
        app.state.log_buffer = log_buffer
        if args.settings is not None:  # #56: the lines also go to the database
            log_buffer.attach(LogStore(args.settings))
        app.state.mqtt = (
            {"enabled": True, "broker": broker.describe(), "prefix": args.mqtt_prefix,
             "discovery_prefix": DISCOVERY_PREFIX}
            if broker is not None
            else {"enabled": False}
        )  # fmt: skip
    except (QuirkError, BrokerError, DevicesError, WriteSetError, SecurityError, OSError) as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2
    work = None
    if broker is not None:
        options = publisher_args(args, [device.id for device in from_args(args)])

        def work() -> Awaitable[None]:
            return mqtt.run_devices(options, broker=broker)

    debug = args.log_level == "debug"
    config = uvicorn.Config(
        app, host=args.listen_host, port=args.listen_port,
        log_level="debug" if debug else "warning", access_log=debug,
    )  # fmt: skip
    server = BridgeServer(config, work)
    try:
        server.run()  # a failed start-up exits with code 3 (uvicorn)
    finally:
        if log_buffer.store is not None:  # write the last lines, the stop included
            log_buffer.store.close()
    return 1 if server.failure is not None else 0


if __name__ == "__main__":
    sys.exit(main())
