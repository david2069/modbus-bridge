"""Tests for the first-run fixes: the bare address, a short log, the connection hint."""

import logging
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from modbus_connection import ModbusConnectionError
from test_api import TOKEN
from test_writes_q6a import make

from modbus_bridge import mqtt, serve
from modbus_bridge.api import create_app

QUIRK_SET = {
    "format": "modbus-bridge/quirk-set", "version": 1, "id": "test-set", "layer": "vendor",
    "match": {"manufacturer": "ExampleMaker"}, "source": "test source text",
    "quirks": [
        {"id": "test-q-hide", "point": "704.WMaxLimPctEna", "hide": True, "reason": "test",
         "source": "a long source for the quirk"},
        {"id": "test-q-off", "point": "704.WMaxLimPct", "hide": True, "reason": "test",
         "source": "another source"},
    ],
}  # fmt: skip


# (1) the bare address opens the web page, without the token


def test_bare_address_redirects_to_the_page() -> None:
    client = TestClient(create_app({}, [TOKEN]))
    answer = client.get("/", follow_redirects=False)
    assert answer.status_code == 307 and answer.headers["location"] == "ui"  # relative (#60)
    assert "<html" in client.get("/").text.lower()


# (2) a short summary at the default level; (3) the detail at debug


def test_summary_at_info(tmp_path: Path, caplog) -> None:
    with caplog.at_level(logging.INFO, logger="modbus_bridge"):
        make(tmp_path, quirk_sets=[QUIRK_SET], quirks_off=["test-q-off"])
    lines = [r for r in caplog.records if r.levelno >= logging.INFO]
    [summary] = [r.getMessage() for r in lines if r.getMessage().startswith("Device unit1:")]
    assert "ExampleMaker ExampleModel SN-PLACEHOLDER, firmware 1.0.0" in summary
    assert "quirk sets test-set apply; 1 quirks active, switched off: test-q-off" in summary
    assert "--log-level debug" in summary
    assert not any("source" in r.getMessage() for r in lines)


def test_detail_at_debug(tmp_path: Path, caplog) -> None:
    with caplog.at_level(logging.DEBUG, logger="modbus_bridge"):
        make(tmp_path, quirk_sets=[QUIRK_SET])
    text = caplog.text
    assert "Quirk set test-set (vendor layer) applies; source: test source text" in text
    assert "source: a long source for the quirk" in text


# (4) the connection hint


def test_could_not_connect_says_what_to_check() -> None:
    text = serve._why(ModbusConnectionError("could not connect to 192.0.2.10:502"))
    assert text.startswith("ModbusConnectionError: could not connect to 192.0.2.10:502 (check")
    assert (
        "nc -vz" in text and "Modbus TCP is turned on" in text and "no other Modbus client" in text
    )
    assert serve._why(ValueError("x")) == "ValueError: x"


# (5) --log-level for run and mqtt


@pytest.mark.parametrize("level", ["debug", "info", "warning"])
def test_log_levels(level: str) -> None:
    import argparse

    parser = argparse.ArgumentParser()
    mqtt.add_log_option(parser)
    assert parser.parse_args(["--log-level", level]).log_level == level
    with pytest.raises(SystemExit):
        parser.parse_args(["--log-level", "loud"])


def test_library_lines_only_at_debug() -> None:
    root = logging.getLogger()
    saved = (root.level, logging.getLogger("tmodbus").level)
    try:
        mqtt.configure_logging("info")
        assert logging.getLogger("tmodbus").level == logging.WARNING
        mqtt.configure_logging("debug")
        assert logging.getLogger("tmodbus").level == logging.DEBUG
    finally:
        root.setLevel(saved[0])
        logging.getLogger("tmodbus").setLevel(saved[1])


def test_both_commands_take_log_level(capsys) -> None:
    for main in (serve.main, mqtt.main):
        with pytest.raises(SystemExit):
            main(["--help"])
        assert "--log-level {debug,info,warning}" in capsys.readouterr().out
