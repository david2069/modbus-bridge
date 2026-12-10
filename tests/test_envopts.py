"""Tests for alignment step 4 part 1: `modbus-bridge run` options from the environment.

Test plan: docs/test-plans/env-settings.md. All values are made up."""

import argparse
import logging
from pathlib import Path

import pytest

from modbus_bridge import envopts, serve


def run_parser() -> argparse.ArgumentParser:
    """`modbus-bridge run`'s own parser, caught before it parses."""
    seen: list[argparse.ArgumentParser] = []

    def stop(parser, argv, environ=None, skip=()):
        seen.append(parser)
        raise SystemExit(0)

    original, envopts.parse = envopts.parse, stop
    try:
        with pytest.raises(SystemExit):
            serve.main([])
    finally:
        envopts.parse = original
    return seen[0]


def parse(env: dict[str, str], argv: list[str] | None = None):
    return envopts.parse(run_parser(), argv or [], env, skip=("SECURITY",))


# T1: typed values


def test_values_are_typed() -> None:
    args, used = parse({"DEVICE_HOST": "192.0.2.10", "DEVICE_PORT": "1502",
                        "LISTEN_PORT": "8090", "INTERVAL": "2.5", "PICS": "p.json"})  # fmt: skip
    assert (args.device_host, args.device_port, args.listen_port, args.interval, args.pics) == (
        "192.0.2.10", 1502, 8090, 2.5, Path("p.json"))  # fmt: skip
    assert used == ["DEVICE_HOST", "DEVICE_PORT", "PICS", "INTERVAL", "LISTEN_PORT"]
    assert envopts.variable(next(a for a in run_parser()._actions if a.dest == "mqtt_ca_file")) == (
        "MQTT_CA_FILE")  # fmt: skip


# T2: a flag wins


def test_flag_wins_over_variable() -> None:
    args, _ = parse({"DEVICE_PORT": "1502", "MQTT": "false"}, ["--device-port", "502", "--mqtt"])
    assert (args.device_port, args.mqtt) == (502, True)


# T3: on/off options


@pytest.mark.parametrize(
    ("raw", "want"),
    [("true", True), ("1", True), ("YES", True), ("on", True),
     ("false", False), ("0", False), ("no", False), ("Off", False)],
)  # fmt: skip
def test_on_off_values(raw: str, want: bool) -> None:
    args, _ = parse({"MQTT": raw, "ALLOW_WRITES": raw, "MQTT_TLS": raw})
    assert (args.mqtt, args.allow_writes, args.mqtt_tls) == (want, want, want)


def test_unknown_on_off_value_stops(capsys) -> None:
    with pytest.raises(SystemExit) as stop:
        parse({"MQTT": "maybe"})
    assert stop.value.code == 2
    assert "MQTT='maybe': use true or false" in capsys.readouterr().err


# T4: repeatable options


def test_lists_and_a_flag_replaces_them() -> None:
    args, _ = parse({"QUIRKS": "a, b", "QUIRK_OFF": "x"})
    assert (args.quirks, args.quirk_off) == ([Path("a"), Path("b")], ["x"])
    args, _ = parse({"QUIRKS": "a,b"}, ["--quirks", "c"])
    assert args.quirks == [Path("c")]


# T5: a bad value stops the start


@pytest.mark.parametrize(
    ("env", "said"),
    [({"DEVICE_PORT": "abc"}, "DEVICE_PORT='abc'"),
     ({"LOG_LEVEL": "loud"}, "LOG_LEVEL='loud': use one of debug, info, warning")],
)  # fmt: skip
def test_bad_value_stops(env: dict[str, str], said: str, capsys) -> None:
    with pytest.raises(SystemExit) as stop:
        parse(env)
    assert stop.value.code == 2
    assert said in capsys.readouterr().err


# T6: empty is unset


def test_empty_is_unset() -> None:
    args, used = parse({"DEVICE_HOST": "  ", "LISTEN_HOST": ""})
    assert (args.device_host, args.listen_host, used) == (None, "127.0.0.1", [])


# T7: SECURITY is still read by security.py


def test_security_is_left_to_security(monkeypatch) -> None:
    args, used = parse({"SECURITY": "on"})
    assert (args.security, used) == (None, [])
    monkeypatch.setenv("SECURITY", "on")
    from modbus_bridge.security import resolve

    assert resolve(args.security, ["t"]).source == "SECURITY"


# T8: the start log names the variables, not their values


def test_start_log_names_the_variables(monkeypatch, caplog) -> None:
    monkeypatch.setenv("DEVICE_PORT", "1502")
    monkeypatch.setenv("MQTT_USERNAME", "made-up-user")
    with caplog.at_level(logging.INFO):
        assert serve.main([]) == 2  # no device: stops after the line
    lines = [r.getMessage() for r in caplog.records if "environment" in r.getMessage()]
    assert lines == ["Settings from the environment: DEVICE_PORT, MQTT_USERNAME"]
    assert "made-up-user" not in caplog.text


# T9: --help says so


def test_help_explains_variables(capsys) -> None:
    with pytest.raises(SystemExit):
        serve.main(["--help"])
    out = " ".join(capsys.readouterr().out.split())
    assert "set by an environment variable" in out
    assert "(--device-host: DEVICE_HOST)" in out
    assert "A flag wins over its variable." in out
