"""Tests for the pure parts of tools/install_smoke.py (#48). All values are made up."""

import importlib.util
import pathlib

_PATH = pathlib.Path(__file__).parent.parent / "tools" / "install_smoke.py"
_spec = importlib.util.spec_from_file_location("install_smoke", _PATH)
smoke = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(smoke)

HA = "homeassistant"


def test_bad_log_lines() -> None:
    log = "\n".join([
        "2026-12-09 10:00:00 INFO modbus_bridge: Web page: http://127.0.0.1:8080/ui",
        "2026-12-09 10:00:01 WARNING modbus_bridge.poller: Poll failed",
        "2026-12-09 10:00:02 ERROR modbus_bridge.mqtt: broker gone",
        "Traceback (most recent call last):",
        "an ERRORS word is not a level",
    ])  # fmt: skip
    assert smoke.bad_log_lines(log) == [
        "2026-12-09 10:00:02 ERROR modbus_bridge.mqtt: broker gone",
        "Traceback (most recent call last):",
    ]


def test_missing_bridge_configs() -> None:
    both = [
        f"{HA}/binary_sensor/modbus_bridge_bridge/problem/config",
        f"{HA}/sensor/modbus_bridge_bridge/heartbeat/config",
    ]
    assert smoke.missing_bridge_configs(both, HA) == []
    assert smoke.missing_bridge_configs(both[:1], HA) == both[1:]
    assert smoke.missing_bridge_configs([], HA) == both


def test_device_configs_keyed_on_the_serial() -> None:
    # The publisher keys topics on slug(serial), not on --device-id (mqtt_publisher.py);
    # the first CI run (PR #50) found 0 when this matched on "unit1".
    from modbus_bridge.mqtt_publisher import slug

    serial = "SN-PLACEHOLDER-01"
    assert smoke.slug(serial) == slug(serial) == "sn_placeholder_01"
    assert smoke.slug("1234-AB") == slug("1234-AB") == "m1234_ab"
    topics = [
        f"{HA}/sensor/modbus_bridge_sn_placeholder_01_m713_soc/config",
        f"{HA}/sensor/modbus_bridge_sn_placeholder_01_label_battery_operating_mode/config",
        f"{HA}/sensor/modbus_bridge_sn_placeholder_02_m713_soc/config",
        f"{HA}/sensor/modbus_bridge_bridge/heartbeat/config",
        "modbus_bridge/sn_placeholder_01/state",
    ]
    assert smoke.device_configs(topics, HA, serial) == [
        f"{HA}/sensor/modbus_bridge_sn_placeholder_01_label_battery_operating_mode/config",
        f"{HA}/sensor/modbus_bridge_sn_placeholder_01_m713_soc/config",
    ]
    assert smoke.device_configs(topics, HA, "SN-OTHER") == []
    assert smoke.device_configs(topics, HA, "") == []


def test_device_polls() -> None:
    good = {"id": "unit1", "ready": True, "refused": False, "paused": False,
            "last_error": None, "implemented_points": 40}  # fmt: skip
    assert smoke.device_polls(good)[0]
    assert not smoke.device_polls(None)[0]
    for change in ({"ready": False}, {"refused": True}, {"paused": True},
                   {"last_error": "ModbusTimeoutError"}, {"implemented_points": 0},
                   {"implemented_points": None}):  # fmt: skip
        assert not smoke.device_polls({**good, **change})[0], change
