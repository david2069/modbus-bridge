"""The ``modbus-bridge`` command (queue step Q2).

Usage:
    modbus-bridge run ...      the REST API; with --mqtt also the MQTT publisher
    modbus-bridge mqtt ...     the MQTT publisher on its own, a client of the API
    modbus-bridge version      the installed version

``modbus-bridge <command> --help`` lists each command's options. The commands
are named after the sibling FranklinWH bridges': ``run`` as both, ``version`` as
FranklinWH Modbus Bridge's.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from importlib.metadata import version as installed_version

from . import mqtt, serve

PROG = "modbus-bridge"


def _version(argv: list[str], prog: str) -> int:
    print(f"{PROG} {installed_version('modbus-bridge')}")
    return 0


COMMANDS: dict[str, Callable[[list[str], str], int]] = {
    "run": lambda argv, prog: serve.main(argv, prog=prog),
    "mqtt": lambda argv, prog: mqtt.main(argv, prog=prog),
    "version": _version,
}


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else list(argv)
    if argv and argv[0] in COMMANDS:
        return COMMANDS[argv[0]](argv[1:], f"{PROG} {argv[0]}")
    if argv and argv[0] == "--version":
        return _version([], PROG)
    usage = __doc__.split("\n\n")[1]
    if argv and argv[0] in ("-h", "--help"):
        print(usage)
        return 0
    problem = f"unknown command {argv[0]!r}" if argv else "a command is needed"
    print(f"{PROG}: {problem}\n{usage}", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
