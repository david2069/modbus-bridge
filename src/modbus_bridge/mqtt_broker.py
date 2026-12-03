"""Where the publisher's MQTT broker is and how to log in to it (queue step Q1).

The broker comes from the command line, or, when no host is given, from the
Home Assistant Supervisor on HAOS. Nothing is guessed: with neither, the
publisher stops (rule 8). The password is read from a file or from the
Supervisor, and is never logged.
"""

from __future__ import annotations

import argparse
import logging
import os
import ssl
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import httpx

_LOGGER = logging.getLogger(__name__)
SUPERVISOR_URL = "http://supervisor/services/mqtt"
PLAIN_PORT = 1883
TLS_PORT = 8883


class BrokerError(ValueError):
    """The broker settings are missing or contradict each other."""


@dataclass(frozen=True)
class Broker:
    host: str
    port: int
    username: str | None = None
    password: str | None = field(default=None, repr=False)
    tls: bool = False
    ca_file: Path | None = None
    source: str = "options"

    def tls_context(self) -> ssl.SSLContext | None:
        """A context that checks the broker's certificate and host name, or ``None``."""
        if not self.tls:
            return None
        return ssl.create_default_context(cafile=str(self.ca_file) if self.ca_file else None)

    def connect_kwargs(self) -> dict[str, Any]:
        """The ``aiomqtt.Client`` arguments for this broker."""
        return {
            "hostname": self.host,
            "port": self.port,
            "username": self.username,
            "password": self.password,
            "tls_context": self.tls_context(),
        }

    def describe(self) -> str:
        """For the log: everything except the password."""
        login = f"as {self.username!r}" if self.username else "without login"
        tls = f"TLS (CA {self.ca_file})" if self.ca_file else "TLS" if self.tls else "no TLS"
        return f"{self.host}:{self.port}, {login}, {tls}, from {self.source}"


def read_secret(path: Path) -> str:
    """The first line of ``path``, without its line ending."""
    text = path.read_text().splitlines()
    if not text or not text[0]:
        raise BrokerError(f"The MQTT password file {path} is empty")
    return text[0]


async def from_supervisor(
    token: str, transport: httpx.AsyncBaseTransport | None = None
) -> dict[str, Any]:
    """The Supervisor's MQTT service: host, port, username, password and ssl."""
    headers = {"Authorization": f"Bearer {token}"}
    async with httpx.AsyncClient(headers=headers, timeout=10.0, transport=transport) as http:
        try:
            response = await http.get(SUPERVISOR_URL)
        except httpx.HTTPError as err:
            raise BrokerError(
                f"The Supervisor could not be asked for the MQTT broker: {err}"
            ) from err
        if response.status_code != 200:
            raise BrokerError(
                f"The Supervisor has no MQTT broker (HTTP {response.status_code}); "
                "install the Mosquitto add-on, or give --mqtt-host"
            )
        data = response.json().get("data") or {}
    if not data.get("host") or not data.get("port"):
        raise BrokerError("The Supervisor's MQTT answer has no host or port")
    return data


async def resolve(
    args: argparse.Namespace,
    environ: dict[str, str] | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> Broker:
    """The broker from the options, or from the Supervisor when no host is given."""
    environ = dict(os.environ) if environ is None else environ
    if bool(args.mqtt_username) != bool(args.mqtt_password_file):
        raise BrokerError("--mqtt-username and --mqtt-password-file must be given together")
    tls = bool(args.mqtt_tls or args.mqtt_ca_file)
    if args.mqtt_host:
        return Broker(
            host=args.mqtt_host,
            port=args.mqtt_port or (TLS_PORT if tls else PLAIN_PORT),
            username=args.mqtt_username,
            password=read_secret(args.mqtt_password_file) if args.mqtt_password_file else None,
            tls=tls,
            ca_file=args.mqtt_ca_file,
            source="options",
        )
    token = environ.get("SUPERVISOR_TOKEN")
    if not token:
        raise BrokerError(
            "No MQTT broker: give --mqtt-host, or run on HAOS where the Supervisor provides one"
        )
    if args.mqtt_username or args.mqtt_port:
        raise BrokerError("--mqtt-username and --mqtt-port need --mqtt-host")
    data = await from_supervisor(token, transport)
    return Broker(
        host=str(data["host"]),
        port=int(data["port"]),
        username=data.get("username") or None,
        password=data.get("password") or None,
        tls=tls or bool(data.get("ssl")),
        ca_file=args.mqtt_ca_file,
        source="the Home Assistant Supervisor",
    )
