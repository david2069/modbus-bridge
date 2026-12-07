"""Tests for the Logs tab's buffer, filter, export masking and endpoints. Values are made up."""

import json
import logging

from fastapi.testclient import TestClient
from test_api import AUTH, client, service  # noqa: F401 (fixtures)

from modbus_bridge import logbuffer


def record(message: str, level: int = logging.INFO, name: str = "modbus_bridge.service", **extra):
    rec = logging.LogRecord(name, level, __file__, 1, message, None, None)
    rec.__dict__.update(extra)
    return rec


def test_buffer_keeps_fields_device_and_size() -> None:
    buf = logbuffer.LogBuffer(size=3)
    buf.emit(record("Device unit1: set up", logging.WARNING))
    buf.emit(record("other line", device_id="unit2"))
    for i in range(3):
        buf.emit(record(f"line {i}"))
    assert buf.total == 5
    lines = buf.lines()
    assert [e["message"] for e in lines] == ["line 0", "line 1", "line 2"]
    buf2 = logbuffer.LogBuffer()
    buf2.emit(record("Device unit1: set up", logging.WARNING))
    buf2.emit(record("other line", device_id="unit2"))
    first, second = buf2.lines()
    assert (first["level"], first["name"], first["device"]) == (
        "WARNING",
        "modbus_bridge.service",
        "unit1",
    )
    assert second["device"] == "unit2"
    assert isinstance(first["ts"], float)


def test_console_only_and_strict_device_prefix() -> None:
    buf = logbuffer.LogBuffer()
    buf.emit(record("token is abc", console_only=True))
    buf.emit(record("Device demo started (MOCK)"))
    [line] = buf.lines()
    assert line["device"] == ""


def test_buffer_keeps_the_traceback() -> None:
    buf = logbuffer.LogBuffer()
    try:
        raise ValueError("boom")
    except ValueError:
        import sys

        rec = logging.LogRecord("x", logging.ERROR, __file__, 1, "failed", None, sys.exc_info())
    buf.emit(rec)
    assert "ValueError: boom" in buf.lines()[0]["message"]


def test_install_adds_one_buffer() -> None:
    root = logging.getLogger()
    before = list(root.handlers)
    try:
        a = logbuffer.install("info")
        assert logbuffer.install(logging.DEBUG) is a
    finally:
        root.handlers = before


def test_select_filters_as_the_tab() -> None:
    lines = [
        {"level": "INFO", "name": "a", "message": "Device unit1: ok", "device": "unit1"},
        {"level": "WARNING", "name": "b", "message": "Slow READ", "device": ""},
    ]
    assert logbuffer.select(lines, level="WARNING") == [lines[1]]
    assert logbuffer.select(lines, source="a") == [lines[0]]
    assert logbuffer.select(lines, device="unit1") == [lines[0]]
    assert logbuffer.select(lines, search="slow") == [lines[1]]


def test_mask_serials_hosts_and_ips_but_not_loopback() -> None:
    known = logbuffer.known_identifiers(
        [
            {"serial": "SN-PLACEHOLDER-0001", "host": "192.0.2.10"},
            {"serial": None, "host": "127.0.0.1"},
        ]
    )
    text = (
        "SN-PLACEHOLDER-0001 at 192.0.2.10, topic ...DER-0001, peer 198.51.100.7, local 127.0.0.1"
    )
    out = logbuffer.mask(text, known)
    assert "SN-PLACEHOLDER" not in out and "DER-0001" not in out
    assert "192.0.2.10" not in out and "198.51.100.7" not in out
    assert "127.0.0.1" in out
    assert out.count("<SERIAL>") == 2 and out.count("<IP>") == 2


def test_endpoints_need_the_token(client: TestClient) -> None:  # noqa: F811
    for path in ("/api/v1/logs", "/api/v1/logs/export", "/api/v1/devices/unit1/control-log"):
        assert client.get(path).status_code == 401


def test_logs_and_export(client: TestClient) -> None:  # noqa: F811
    buf = logbuffer.LogBuffer()
    client.app.state.log_buffer = buf
    buf.emit(record("Device unit1: read SN-PLACEHOLDER at 192.0.2.10", logging.WARNING))
    buf.emit(record("all fine"))
    body = client.get("/api/v1/logs", headers=AUTH).json()
    assert [e["message"] for e in body["logs"]][-1] == "all fine"
    assert body["total"] == 2 and body["kept"] == logbuffer.SIZE
    text = client.get("/api/v1/logs/export?level=WARNING", headers=AUTH)
    assert text.headers["content-type"].startswith("text/plain")
    assert "attachment; filename=modbus_bridge_log.txt" in text.headers["content-disposition"]
    assert "SN-PLACEHOLDER" not in text.text and "192.0.2.10" not in text.text
    assert "all fine" not in text.text and "WARNING" in text.text
    data = json.loads(client.get("/api/v1/logs/export?format=json", headers=AUTH).text)
    assert data["count"] == 2 and data["logs"][0]["message"].startswith(
        "Device unit1: read <SERIAL>"
    )


def test_control_log_off_without_settings(client: TestClient) -> None:  # noqa: F811
    body = client.get("/api/v1/devices/unit1/control-log", headers=AUTH).json()
    assert body["off"] is True and body["entries"] == []


def test_page_has_the_logs_tab(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    assert 'data-tab="logs"' in page and 'data-tab="audit"' not in page
    for label in ("App log", "Modbus", "Integrations", "Writes", "Audit"):
        assert f'"{label}"]' in page


# #16: every form of a serial is masked


def test_mask_slug_and_case_forms_of_a_serial() -> None:
    # Dashes make the slug (fwh_ab12_cd34) differ from the serial in more than case.
    known = logbuffer.known_identifiers([{"serial": "FWH-AB12-CD34", "host": None}])
    for text in (
        "Publishing unit1 to MQTT under modbus_bridge/fwh_ab12_cd34",
        "unique id fwh_ab12_cd34_713_soc",
        "lower fwh-ab12-cd34 and mixed FwH-Ab12-cD34",
    ):
        out = logbuffer.mask(text, known).lower()
        assert "ab12" not in out and "cd34" not in out, out
        assert "<serial>" in out


def test_mask_slug_of_a_serial_starting_with_a_digit() -> None:
    known = logbuffer.known_identifiers([{"serial": "1005-0012-AB", "host": None}])
    out = logbuffer.mask("unique id m1005_0012_ab_713_soc", known).lower()
    assert "0012" not in out and "<serial>" in out


def test_export_masks_a_refused_devices_serial(client: TestClient, service) -> None:  # noqa: F811
    buf = logbuffer.LogBuffer()
    client.app.state.log_buffer = buf
    service.refused_serial = "SN-OTHER-9999"
    message = ("Device unit1 refused: another device answers at this address: "
               "it reports ExampleMaker ExampleModel SN-OTHER-9999")  # fmt: skip
    buf.emit(record(message, logging.ERROR))
    text = client.get("/api/v1/logs/export?format=text", headers=AUTH).text
    assert "SN-OTHER-9999" not in text and "9999" not in text
