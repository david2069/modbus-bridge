"""Tests for the baseline layer (design L1), first() and when, and the shipped baseline set."""

import asyncio
import socket

import pytest
from modbus_connection import ModbusTcpParams
from modbus_connection.tmodbus import ModbusConnection
from test_evaluator import outputs, rule, rules_set, run
from test_quirks import IDENT, active, quirk_set, state
from test_sunspec_sim import sim

from modbus_bridge.evaluator import Missing
from modbus_bridge.quirks import BASELINE_SET, QuirkSet, load_sets
from modbus_bridge.service import DeviceService
from modbus_bridge.sunspec import DeviceIdentity

OTHER = DeviceIdentity("AnotherMaker", "Box", None, "1.0", "SN-PLACEHOLDER", 1)


def baseline(*rules: dict) -> dict:
    return quirk_set("baseline", set_id="test-baseline") | {"match": {}, "rules": list(rules)}


def test_first_gives_the_first_value_there() -> None:
    assert run("first(a, b, c)", b=2, c=3) == 2
    assert run("first(a, 7)") == 7
    with pytest.raises(Missing):
        run("first(a, b)")


def test_when_false_or_missing_gives_no_value_and_is_not_failing() -> None:
    found = active(rules_set(rule("r", "x", "a", {"a": "raw.a", "k": "raw.k"}, when="k == 4")))
    out = outputs(found, state("raw.a", 5), state("raw.k", 4))["label.x"]
    assert (out.value, out.trace["when"]) == (5, True)
    out = outputs(found, state("raw.a", 5), state("raw.k", 82))["label.x"]
    assert (out.value, out.trace["when"]) == (None, False)
    out = outputs(found, state("raw.a", 5), state("raw.k", None))["label.x"]
    assert (out.value, out.trace["missing"]) == (None, "k")
    assert found.report()["rules"][0]["state"] == "active"
    assert found.report()["rules"][0]["when"] == "k == 4"


def test_baseline_matches_any_maker_and_a_vendor_rule_overrides_it() -> None:
    base = baseline(rule("b", "x", "1", {}))
    assert outputs(active(base, identity=OTHER))["label.x"].value == 1
    found = active(base, rules_set(rule("v", "x", "2", {})))
    assert outputs(found)["label.x"].value == 2
    assert {r["id"]: r["state"] for r in found.report()["rules"]} == {
        "b": "overridden",
        "v": "active",
    }
    found = active(base, rules_set(rule("v", "x", "2", {})), off=["v"])
    assert outputs(found)["label.x"].value == 1


def test_baseline_needs_an_empty_match() -> None:
    with pytest.raises(Exception, match="manufacturer"):
        QuirkSet.from_json(baseline() | {"match": {"manufacturer": "ExampleMaker"}})


def test_baseline_set_loads_once_with_its_directory() -> None:
    sets = load_sets([BASELINE_SET, BASELINE_SET.parent])
    assert [s.id for s in sets].count("baseline-sunspec") == 1
    assert sets[0].layer == "baseline"


def active_shipped(identity=IDENT, off=()):
    from modbus_bridge.quirks import ActiveQuirks

    return ActiveQuirks(load_sets([BASELINE_SET]), identity, off)


@pytest.mark.parametrize(
    ("points", "power", "energy"),
    [
        ({"103.W": 3000, "103.WH": 9, "120.DERTyp": 4}, 3000, 9),
        ({"101.W": 800, "101.WH": 7, "120.DERTyp": 4}, 800, 7),
        ({"103.W": 3000, "103.WH": 9, "120.DERTyp": 82}, None, None),  # hybrid: not solar alone
        ({"103.W": 3000, "103.WH": 9}, None, None),  # no model 120
        ({"120.DERTyp": 4}, None, None),
    ],
)
def test_shipped_solar_rules(points: dict, power, energy) -> None:
    out = outputs(active_shipped(), *(state(k, v) for k, v in points.items()))
    assert out["label.solar_total_power"].value == power
    assert out["label.solar_energy_total"].value == energy


def test_shipped_rules_switch_off() -> None:
    found = active_shipped(off=["base-solar-power"])
    out = outputs(found, state("103.W", 3000), state("120.DERTyp", 4))
    assert "label.solar_total_power" not in out


def test_the_simulator_gets_solar_from_model_103() -> None:
    """End to end over TCP: the P1 step 9 inverter (models 103, 120 DERTyp 4, 160)."""

    async def go():
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        server = await sim.SunSpecSimulator(sim.inverter_models).start("127.0.0.1", port)
        connection = ModbusConnection(ModbusTcpParams(host="127.0.0.1", port=port), timeout=5)
        try:
            await connection.connect()
            service = DeviceService(
                "sim", connection.for_unit(1), interval=60, reads=1, read_interval=0,
                quirk_sets=load_sets([BASELINE_SET]),
            )  # fmt: skip
            await service.setup()
            await service.poll_once()
            return dict(service.poller.snapshot)
        finally:
            await connection.close()
            server.close()
            await server.wait_closed()

    points = asyncio.run(go())
    assert points["label.solar_total_power"].value == points["103.W"].value
    assert points["label.solar_total_power"].value > 0
    assert points["label.solar_energy_total"].value == points["103.WH"].value
    assert points["label.solar_total_power"].trace["inputs"]["w3"]["key"] == "103.W"


def test_serve_always_loads_the_baseline_set(tmp_path) -> None:
    import argparse

    from modbus_bridge.serve import build

    (tmp_path / "token").write_text("not-secret\n")
    args = argparse.Namespace(
        token_file=tmp_path / "token", pics=None, quirks=[BASELINE_SET.parent],
        quirk_off=["base-solar-power"], device_host="192.0.2.10", device_port=502, timeout=1.0,
        device_id=None, unit=1, interval=5.0, user_quirks=None, settings=None,
        allow_writes=False, devices=None,
    )  # fmt: skip
    build(args)  # the baseline id is known, and the directory holding it loads it once
    args.quirks = []
    build(args)
