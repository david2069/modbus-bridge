"""The Home Assistant add-on's start (#60): its options become ``modbus-bridge run``'s
environment variables (#58), then the bridge runs.

Modelled on franklinwh-direct-connect-bridge c78271b ``ha_options.py`` (MIT): each option
``key`` in ``/data/options.json`` is the variable ``KEY``, booleans as ``true``/``false``.
Here it is Python, not a shell script, so it is tested without a Supervisor.

The add-on fixes the rest: it listens on 0.0.0.0:8080 (ingress), keeps its settings,
control log and logs in ``/data``, and loads the shipped quirk sets. The broker comes
from the Supervisor (``mqtt_broker``), so there is no broker option.

    python3 -m modbus_bridge.addon [/data/options.json]

At start it prints one line naming the version and the commit pip recorded for the install
(``direct_url.json``), so a log shows which code runs; G1 reads it (#106).
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from collections.abc import Mapping
from importlib import metadata
from pathlib import Path
from typing import Any

PACKAGE = Path(__file__).parent
OPTIONS = Path("/data/options.json")

#: Set by the add-on, not by its options.
FIXED = {
    "LISTEN_HOST": "0.0.0.0",
    "LISTEN_PORT": "8080",
    "SETTINGS": "/data",
    "QUIRKS": str(PACKAGE / "quirk_sets"),
}


class AddonError(Exception):
    pass


def _pics(value: str) -> str:
    """A shipped profile's name (``SM-000028``) is its file; anything else is a path."""
    if "/" in value:
        return value
    name = value if value.endswith(".json") else f"{value}.json"
    return str(PACKAGE / "pics_profiles" / name)


def environment(options: Mapping[str, Any]) -> dict[str, str]:
    """The variables for ``options``: one per option that has a value, then FIXED."""
    env: dict[str, str] = {}
    for key, value in options.items():
        if value is None or value == "":
            continue
        if isinstance(value, bool):
            text = "true" if value else "false"
        else:
            text = _pics(str(value)) if key == "pics" else str(value)
        env[key.upper()] = text
    env.update(FIXED)
    return env


def read(path: Path) -> dict[str, Any]:
    try:
        options = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as err:
        raise AddonError(f"{path}: {err}") from err
    if not isinstance(options, dict):
        raise AddonError(f"{path}: not a JSON object")
    return options


def installed() -> str:
    """ "Modbus Connection Bridge <version>, installed from commit <full commit>", or says the
    install names no commit (not from git, or no record), never a guess (rule 8)."""
    try:
        dist = metadata.distribution("modbus-bridge")
        version = dist.version
        record = json.loads(dist.read_text("direct_url.json") or "{}")
    except (metadata.PackageNotFoundError, ValueError) as err:
        return f"Modbus Connection Bridge: installed commit not known ({err})"
    commit = str((record.get("vcs_info") or {}).get("commit_id") or "")
    if re.fullmatch(r"[0-9a-f]{40}", commit):
        return f"Modbus Connection Bridge {version}, installed from commit {commit}"
    return f"Modbus Connection Bridge {version}, installed commit not recorded (not a git install)"


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    path = Path(argv[0]) if argv else OPTIONS
    try:
        env = environment(read(path))
    except AddonError as err:
        print(f"Error: {err}", file=sys.stderr)
        return 2
    print(installed(), flush=True)
    command = shutil.which("modbus-bridge") or "modbus-bridge"
    os.execvpe(command, [command, "run"], {**os.environ, **env})
    return 0  # not reached


if __name__ == "__main__":
    sys.exit(main())
