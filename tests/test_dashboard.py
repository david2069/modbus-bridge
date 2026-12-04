"""The dashboard's cards name only points that exist: a SunSpec point or a FranklinWH label."""

import json
import re
from pathlib import Path

PKG = Path(__file__).parent.parent / "src" / "modbus_bridge"
PAGE = (PKG / "ui" / "index.html").read_text()


def dashboard_keys() -> set[str]:
    start = PAGE.index("const DASH = [")
    block = PAGE[start : PAGE.index("];", start)]
    keys = set(re.findall(r'(?:key|ring): "([^"]+)"', block))
    keys |= set(
        re.findall(r'"(label\.[a-z_0-9]+)"', PAGE[start : PAGE.index("function renderDevices")])
    )
    return keys


def sunspec_points(model: str) -> set[str]:
    data = json.loads((PKG / "sunspec_models" / "json" / f"model_{model}.json").read_text())
    return {p["name"] for p in data["group"]["points"]}


def labels() -> set[str]:
    data = json.loads((PKG / "quirk_sets" / "franklinwh.json").read_text())
    return {"label." + rule["output"] for rule in data["rules"]}


def test_every_dashboard_key_exists() -> None:
    keys = dashboard_keys()
    assert len(keys) > 25
    known = labels()
    missing = []
    for key in keys:
        if key.startswith("label."):
            ok = key in known
        else:
            model, name = key.split(".", 1)
            ok = name in sunspec_points(model)
        if not ok:
            missing.append(key)
    assert missing == []


def test_missing_values_are_a_dash_never_zero() -> None:
    # Rule 8: valueParts gives null for no value, and valueEl shows "—".
    assert "if (!p || noValue(p)) return null;" in PAGE
    assert 'span.textContent = "—"' in PAGE


def test_dashboard_opens_first() -> None:
    assert 'tab = "dashboard"' in PAGE
    assert 'data-tab="dashboard" aria-selected="true"' in PAGE
