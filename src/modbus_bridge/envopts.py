"""Command options from environment variables (alignment step 4).

Named as both sibling bridges name theirs: the setting's name in capitals, with no prefix
(franklinwh-direct-connect-bridge c78271b ``config.py``: ``FWH_HOST``, ``MQTT_HOST``;
franklinwh-modbus-bridge 4049fa9 ``config/mqtt_broker.py``: ``MQTT_HOST``, ``MQTT_PORT``)
(MIT). Here the option ``--device-host`` is ``DEVICE_HOST``.

A variable only sets the option's default, so a flag on the command line wins, as
``--security`` already wins over ``SECURITY``. An empty variable counts as unset. A value
that cannot be read stops the start with the variable's name (rule 8), where
franklinwh-modbus-bridge skips a bad port without a word.
"""

from __future__ import annotations

import argparse
import os
from collections.abc import Mapping

TRUE = ("1", "true", "yes", "on")
FALSE = ("0", "false", "no", "off")

EPILOG = (
    "Each option can also be set by an environment variable: its name in capitals, "
    "with _ for - (--device-host: DEVICE_HOST). On/off options take true or false; "
    "repeatable ones a comma-separated list. A flag wins over its variable."
)


def variable(action: argparse.Action) -> str | None:
    """The variable for an option, or None for one without a long name."""
    long = next((s for s in action.option_strings if s.startswith("--")), None)
    return long[2:].replace("-", "_").upper() if long else None


def _convert(action: argparse.Action, name: str, raw: str) -> object:
    if isinstance(action, argparse._StoreTrueAction):
        if raw.lower() in TRUE:
            return True
        if raw.lower() in FALSE:
            return False
        raise ValueError(f"{name}={raw!r}: use true or false")
    convert = action.type or str
    many = isinstance(action, argparse._AppendAction)
    items = [s.strip() for s in raw.split(",")] if many else [raw]
    values = []
    for item in items:
        try:
            value = convert(item)  # type: ignore[operator]
        except (TypeError, ValueError) as err:
            raise ValueError(f"{name}={raw!r}: {err}") from err
        if action.choices is not None and value not in action.choices:
            choices = ", ".join(map(str, action.choices))
            raise ValueError(f"{name}={raw!r}: use one of {choices}")
        values.append(value)
    return values if many else values[0]


def parse(
    parser: argparse.ArgumentParser,
    argv: list[str] | None,
    environ: Mapping[str, str] | None = None,
    skip: tuple[str, ...] = (),
) -> tuple[argparse.Namespace, list[str]]:
    """Parse ``argv`` with each set variable as its option's default; return the
    arguments and the variables used, in order. ``skip`` names variables read elsewhere
    (``SECURITY``). A bad value is a parser error (exit 2), as a bad flag is. A repeatable
    option takes the variable's list only when no flag gives one."""
    environ = os.environ if environ is None else environ
    parser.epilog = EPILOG
    used, lists = [], {}
    for action in parser._actions:
        name = variable(action)
        if name is None or name in skip or isinstance(action, argparse._HelpAction):
            continue
        raw = environ.get(name, "").strip()
        if not raw:
            continue
        try:
            value = _convert(action, name, raw)
        except ValueError as err:
            parser.error(str(err))
        if isinstance(action, argparse._AppendAction):
            lists[action.dest] = (action.default, value)
        else:
            action.default = value
        used.append(name)
    args = parser.parse_args(argv)
    for dest, (default, value) in lists.items():
        if getattr(args, dest) == default:  # no flag given
            setattr(args, dest, value)
    return args, used
