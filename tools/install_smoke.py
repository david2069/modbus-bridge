#!/usr/bin/env python3
"""Install smoke check (#48): does a fresh install start, poll its device and, with MQTT,
publish to the broker? Run against a bridge just installed from this checkout by Docker
Compose or pip, with franklinwh-gateway-emulator as the device (rule 6: never a real
device). The workflow (.github/workflows/install-smoke.yml) does the installing.

Modelled on franklinwh-direct-connect-bridge c6a577c and franklinwh-modbus-bridge c7059a3
``tools/install_smoke.py`` (MIT), the shared fwh-tools "install-smoke" spec: the same checks
and output, with this bridge's values in BRIDGE. Two differences, because this bridge takes
its device on the command line and publishes it to Home Assistant:

1. "the device polls" replaces "a mock gateway can be added" and "the mock gateway polls";
2. with MQTT, the device's discovery configs must be retained, where the siblings check that
   a mock publishes none.

    install_smoke.py --base http://127.0.0.1:8080 --version 0.0.1 [--token-file data/token] \
        [--mqtt 127.0.0.1:1883 [--mqtt-user U --mqtt-password-file F]] \
        (--log bridge.log | --log-cmd "docker compose logs") --out smoke/

Stdlib only, plus paho-mqtt for --mqtt. Exit 0 when every check passes.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request

#: The only bridge-specific part.
BRIDGE = {
    "health": "/api/v1/health",
    "devices": "/api/v1/devices",
    "discovery_prefix": "homeassistant",
    "topic_prefix": "modbus_bridge",
    # The bridge's own HA device: published whenever MQTT is on (bridge_device.py).
    "bridge_configs": (
        "binary_sensor/modbus_bridge_bridge/problem",
        "sensor/modbus_bridge_bridge/heartbeat",
    ),
}

#: Log lines that fail the run. A fresh install with defaults should log neither.
BAD_LOG = re.compile(r"\bERROR\b|Traceback \(most recent call last\)")


def http(base: str, path: str, token: str = "", timeout: float = 10) -> tuple[int, object]:
    headers = {"Authorization": f"Bearer {token}"} if token else {}
    req = urllib.request.Request(base + path, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            raw = r.read()
            return r.status, (json.loads(raw) if raw else None)
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode(errors="replace")[:500]


def public(text: str) -> str:
    """``text`` with the home folder shown as ``~``: summaries go into public pull requests
    (rule 4, #74)."""
    home = str(pathlib.Path.home())
    return text.replace(home, "~") if home not in ("", "/") else text


def bad_log_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if BAD_LOG.search(ln)]


def missing_bridge_configs(topics, prefix: str) -> list[str]:
    """The bridge's own discovery config topics that aren't retained on the broker."""
    want = [f"{prefix}/{t}/config" for t in BRIDGE["bridge_configs"]]
    return [t for t in want if t not in set(topics)]


def slug(text: str) -> str:
    """As src/modbus_bridge/mqtt_publisher.py ``slug``, copied so this stays stdlib-only."""
    out = re.sub(r"[^0-9a-z]+", "_", text.lower()).strip("_")
    return f"m{out}" if out[:1].isdigit() else out


def device_configs(topics, prefix: str, serial: str) -> list[str]:
    """Retained discovery config topics of the device with ``serial``: the publisher keys
    them on the serial's slug, not on ``--device-id`` (mqtt_publisher.py)."""
    if not serial:
        return []
    start = f"{prefix}/sensor/{BRIDGE['topic_prefix']}_{slug(serial)}_"
    return sorted(t for t in topics if t.startswith(start) and t.endswith("/config"))


def device_polls(device) -> tuple[bool, str]:
    """Ready, not refused or paused, no error, and some points implemented."""
    if not isinstance(device, dict):
        return False, "no device listed"
    ok = (
        device.get("ready") is True
        and not device.get("refused")
        and not device.get("paused")
        and not device.get("last_error")
        and (device.get("implemented_points") or 0) > 0
    )
    keys = ("id", "ready", "refused", "paused", "last_error", "implemented_points")
    return ok, ", ".join(f"{k}={device.get(k)!r}" for k in keys)


def retained_topics(hostport: str, prefix: str, user: str, password: str, wait_s: float = 5.0):
    import paho.mqtt.client as mqtt

    host, _, port = hostport.partition(":")
    got: set[str] = set()
    c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="install-smoke")
    if user:
        c.username_pw_set(user, password)
    c.on_message = lambda _c, _u, m: m.retain and m.payload and got.add(m.topic)
    c.connect(host, int(port or 1883))
    c.subscribe(prefix + "/#")
    c.loop_start()
    time.sleep(wait_s)
    c.loop_stop()
    c.disconnect()
    return sorted(got)


def _first_line(path: str) -> str:
    return pathlib.Path(path).read_text().splitlines()[0].strip() if path else ""


def main(argv=None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--base", required=True)
    p.add_argument("--version", default="", help="the version under test; health must report it")
    p.add_argument("--token-file", default="", help="the API token, when Security is on")
    p.add_argument("--mqtt", default="", help="host:port of the broker the bridge publishes to")
    p.add_argument("--mqtt-user", default="")
    p.add_argument("--mqtt-password-file", default="")
    lg = p.add_mutually_exclusive_group(required=True)
    lg.add_argument("--log", help="the bridge's log file, read at the end")
    lg.add_argument("--log-cmd", help="a command that prints the bridge's log, run at the end")
    p.add_argument("--out", required=True)
    p.add_argument("--timeout", type=float, default=180)
    a = p.parse_args(argv)
    out = pathlib.Path(a.out)
    (out / "api").mkdir(parents=True, exist_ok=True)
    token = _first_line(a.token_file)
    results: list[dict] = []

    def check(name, ok, detail=""):
        detail = public(str(detail))
        results.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)
        return ok

    def save(name, obj):
        (out / "api" / f"{name}.json").write_text(json.dumps(obj, indent=1, default=str))

    deadline = time.monotonic() + a.timeout
    st, live = None, None
    while time.monotonic() < deadline:
        try:
            st, live = http(a.base, BRIDGE["health"], timeout=4)
            if st == 200:
                break
        except OSError:
            pass
        time.sleep(2)
    save("health", live)
    got = live.get("version") if isinstance(live, dict) else None
    if check(
        "the bridge answers its health check",
        st == 200 and (not a.version or got == a.version),
        f"HTTP {st}, version {got}" + (f" (want {a.version})" if a.version else ""),
    ):
        device, detail, devices = None, "", None
        while time.monotonic() < deadline:
            st, devices = http(a.base, BRIDGE["devices"], token)
            device = devices[0] if isinstance(devices, list) and devices else None
            ok, detail = device_polls(device)
            if ok:
                break
            time.sleep(3)
        save("devices", devices)
        polls = check("the device polls", device_polls(device)[0], f"HTTP {st}; {detail}")

        if a.mqtt:
            prefix = BRIDGE["discovery_prefix"]
            password = _first_line(a.mqtt_password_file)
            serial = ((device or {}).get("identity") or {}).get("serial", "")
            topics: list[str] = []
            while time.monotonic() < deadline:
                topics = retained_topics(a.mqtt, prefix, a.mqtt_user, password)
                if not missing_bridge_configs(topics, prefix) and (
                    not polls or device_configs(topics, prefix, serial)
                ):
                    break
            save("retained-topics", topics)
            missing = missing_bridge_configs(topics, prefix)
            check(
                "the bridge's own discovery configs are retained on the broker",
                not missing,
                f"missing {', '.join(missing)}"
                if missing
                else f"{len(BRIDGE['bridge_configs'])} of {len(topics)} retained topics",
            )
            mine = device_configs(topics, prefix, serial)
            check(
                "the device's discovery configs are retained on the broker",
                bool(mine),
                f"{len(mine)} retained for the device's serial",
            )

    if a.log_cmd:
        log = subprocess.run(a.log_cmd, shell=True, capture_output=True, text=True).stdout
    else:
        f = pathlib.Path(a.log)
        log = f.read_text(errors="replace") if f.exists() else ""
    (out / "bridge.log").write_text(log)
    bad = bad_log_lines(log)
    check("the log was captured", bool(log), a.log or a.log_cmd)
    check("no ERROR or Traceback in the log", not bad, "; ".join(bad[:5]))

    passed = sum(r["ok"] for r in results)
    (out / "summary.json").write_text(
        json.dumps(
            {
                "base": a.base,
                "mqtt": a.mqtt or None,
                "passed": passed,
                "total": len(results),
                "checks": results,
            },
            indent=1,
        )
    )
    print(f"RESULT: {passed}/{len(results)} checks passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
