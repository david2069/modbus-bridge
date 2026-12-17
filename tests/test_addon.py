"""Tests for #60: the Home Assistant add-on.

Test plan: docs/test-plans/60-ha-addon.md. All values are made up."""

import json
import re
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient
from test_api import client, service  # noqa: F401 (fixtures)

from modbus_bridge import addon

ROOT = Path(__file__).parents[1]
CONFIG = ROOT / "addon" / "config.yaml"


def options_file(tmp_path: Path, options: dict) -> Path:
    path = tmp_path / "options.json"
    path.write_text(json.dumps(options))
    return path


# T1: options become variables


def test_options_become_variables() -> None:
    env = addon.environment({"device_host": "192.0.2.10", "device_port": 1502, "unit": 3,
                             "interval": 2.5, "mqtt": True, "allow_writes": False,
                             "log_level": "debug"})  # fmt: skip
    assert env == {
        "DEVICE_HOST": "192.0.2.10", "DEVICE_PORT": "1502", "UNIT": "3", "INTERVAL": "2.5",
        "MQTT": "true", "ALLOW_WRITES": "false", "LOG_LEVEL": "debug",
        "LISTEN_HOST": "0.0.0.0", "LISTEN_PORT": "8080", "SETTINGS": "/data",
        "QUIRKS": str(addon.PACKAGE / "quirk_sets"),
    }  # fmt: skip
    assert Path(env["QUIRKS"]).is_dir()


# T2: pics by name or path


def test_pics_by_name_or_path() -> None:
    shipped = addon.environment({"pics": "SM-000028"})["PICS"]
    assert Path(shipped) == addon.PACKAGE / "pics_profiles" / "SM-000028.json"
    assert Path(shipped).is_file()
    assert addon.environment({"pics": "SM-000028.json"})["PICS"] == shipped
    assert addon.environment({"pics": "/config/my.json"})["PICS"] == "/config/my.json"
    assert "PICS" not in addon.environment({"pics": ""})
    assert "PICS" not in addon.environment({})


# T3: a missing or broken options file stops the start


@pytest.mark.parametrize("text", [None, "{not json", "[1, 2]"])
def test_bad_options_file_stops(tmp_path: Path, text: str | None, capsys) -> None:
    path = tmp_path / "options.json"
    if text is not None:
        path.write_text(text)
    assert addon.main([str(path)]) == 2
    assert f"Error: {path}" in capsys.readouterr().err


# T4: main runs `modbus-bridge run` with that environment


def test_main_runs_the_bridge(tmp_path: Path, monkeypatch) -> None:
    ran = {}

    def execvpe(file, args, env):
        ran.update(file=file, args=args, env=env)

    monkeypatch.setattr(addon.os, "execvpe", execvpe)
    monkeypatch.setenv("SUPERVISOR_TOKEN", "made-up")
    addon.main([str(options_file(tmp_path, {"device_host": "192.0.2.10", "mqtt": False}))])
    assert ran["args"][1:] == ["run"]
    assert Path(ran["args"][0]).name == "modbus-bridge"
    assert ran["env"]["DEVICE_HOST"] == "192.0.2.10" and ran["env"]["MQTT"] == "false"
    assert ran["env"]["SETTINGS"] == "/data"
    assert ran["env"]["SUPERVISOR_TOKEN"] == "made-up"  # the broker lookup needs it


# T5: <base href> from X-Ingress-Path


def test_base_href_follows_ingress(client: TestClient) -> None:  # noqa: F811
    prefix = "/api/hassio_ingress/AbC-12_x"
    page = client.get("/ui", headers={"X-Ingress-Path": prefix}).text
    assert f'<base href="{prefix}/">' in page
    assert '<base href="/">' in client.get("/ui").text


@pytest.mark.parametrize(
    "header", ["//evil.example", "https://evil.example", '/a"><script>', "relative", " "]
)  # fmt: skip
def test_odd_ingress_header_is_ignored(client: TestClient, header: str) -> None:  # noqa: F811
    page = client.get("/ui", headers={"X-Ingress-Path": header}).text
    assert len(re.findall(r"<base href=", page)) == 1
    assert '<base href="/">' in page


# T6: no absolute paths left in the page


def test_page_has_no_absolute_paths(client: TestClient) -> None:  # noqa: F811
    page = client.get("/ui").text
    rest = page.replace('<base href="/">', "")
    assert not re.findall(r"""(?:href|src)\s*=\s*["']/(?!["'])""", rest)
    assert not re.findall(r"""["'`]/(?:api|ui|docs)\b""", page)
    assert 'const API = "api/v1";' in page


# T7: the bare address redirects relatively


def test_root_redirect_is_relative(client: TestClient) -> None:  # noqa: F811
    answer = client.get("/", follow_redirects=False, headers={"X-Ingress-Path": "/x"})
    assert answer.headers["location"] == "ui"


# T8: the add-on's files agree


def test_addon_files_agree() -> None:
    config = yaml.safe_load(CONFIG.read_text())
    assert config["slug"] == "modbus_bridge"
    assert config["ingress_port"] == 8080 == int(addon.FIXED["LISTEN_PORT"])
    assert set(config["options"]) <= set(config["schema"])
    flags = {"device_host", "device_port", "unit", "pics", "interval", "mqtt", "allow_writes",
             "log_level"}  # fmt: skip
    assert set(config["schema"]) == flags
    dockerfile = (ROOT / "addon" / "Dockerfile").read_text()
    assert f"ARG BRIDGE_REF=v{config['version']}\n" in dockerfile
    build = yaml.safe_load((ROOT / "addon" / "build.yaml").read_text())
    assert set(build["build_from"]) == set(config["arch"])
    assert yaml.safe_load((ROOT / "repository.yaml").read_text())["name"] == (
        "Modbus Connection Bridge")  # fmt: skip


def test_every_option_is_a_run_option() -> None:
    """Each add-on option must be a variable `modbus-bridge run` reads (#58)."""
    from test_envopts import run_parser

    from modbus_bridge import envopts

    known = {envopts.variable(a) for a in run_parser()._actions}
    schema = yaml.safe_load(CONFIG.read_text())["schema"]
    assert {k.upper() for k in schema} <= known
    assert set(addon.FIXED) <= known


# #69: the Supervisor's token must reach the bridge


def test_cmd_keeps_the_container_environment() -> None:
    """s6 starts CMD with the environment reset; without with-contenv SUPERVISOR_TOKEN is
    lost and, with MQTT on, the add-on stops: "No MQTT broker" (found on the HAOS VM, #67)."""
    dockerfile = (ROOT / "addon" / "Dockerfile").read_text()
    cmd = [line for line in dockerfile.splitlines() if line.startswith("CMD ")]
    assert cmd == ['CMD ["/usr/bin/with-contenv", "python3", "-m", "modbus_bridge.addon"]']


# The add-on's store page (#70), after franklinwh-modbus-bridge tests/unit/test_addon_release.py
# and franklinwh-direct-connect-bridge tests/test_ingress_base_path.py.


def test_the_addon_ships_an_icon_and_a_logo() -> None:
    for name, size in (("icon.png", (128, 128)), ("logo.png", (250, 150))):
        f = ROOT / "addon" / name
        assert f.is_file(), f"addon/{name} is missing: the Supervisor shows its default icon"
        head = f.read_bytes()[:24]
        assert head[:8] == b"\x89PNG\r\n\x1a\n"
        assert (int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")) == size


def test_the_icons_are_what_the_tool_draws(tmp_path: Path) -> None:
    """Generated, not opaque binaries: the committed files are the tool's output."""
    import runpy

    runpy.run_path(str(ROOT / "tools" / "make_addon_icons.py"))["main"]([str(tmp_path)])
    for name in ("icon.png", "logo.png"):
        assert (tmp_path / name).read_bytes() == (ROOT / "addon" / name).read_bytes(), name


def test_the_addon_changelog_leads_with_this_version() -> None:
    text = (ROOT / "addon" / "CHANGELOG.md").read_text(encoding="utf-8")
    versions = re.findall(r"^## (\d+\.\d+\.\d+)", text, flags=re.M)
    assert versions, "addon/CHANGELOG.md has no '## x.y.z' entries"
    version = re.search(r'^version: "([^"]+)"', CONFIG.read_text(encoding="utf-8"), re.M)
    assert version and versions[0] == version.group(1)


# #106: the start line names the version and the commit pip recorded, or says it has none.


class Dist:
    def __init__(self, record):
        self.version, self.record = "9.9.9", record

    def read_text(self, name):
        assert name == "direct_url.json"
        return self.record


COMMIT = "0123456789abcdef0123456789abcdef01234567"  # made up


@pytest.mark.parametrize(
    ("record", "line"),
    [
        (json.dumps({"url": "https://example.invalid/x.git",
                     "vcs_info": {"vcs": "git", "commit_id": COMMIT}}),
         f"Modbus Connection Bridge 9.9.9, installed from commit {COMMIT}"),
        (json.dumps({"url": "file:///src", "dir_info": {"editable": True}}),
         "Modbus Connection Bridge 9.9.9, installed commit not recorded (not a git install)"),
        (None, "Modbus Connection Bridge 9.9.9, installed commit not recorded (not a git install)"),
        (json.dumps({"vcs_info": {"commit_id": "v0.4.0"}}),
         "Modbus Connection Bridge 9.9.9, installed commit not recorded (not a git install)"),
    ],
)  # fmt: skip
def test_the_start_line(monkeypatch, record, line) -> None:
    monkeypatch.setattr(addon.metadata, "distribution", lambda name: Dist(record))
    assert addon.installed() == line


def test_the_start_line_without_the_package(monkeypatch) -> None:
    def missing(name):
        raise addon.metadata.PackageNotFoundError(name)

    monkeypatch.setattr(addon.metadata, "distribution", missing)
    assert addon.installed().startswith("Modbus Connection Bridge: installed commit not known")


def test_the_start_line_is_printed_before_the_bridge_runs(tmp_path, monkeypatch, capsys) -> None:
    options = tmp_path / "options.json"
    options.write_text("{}")
    monkeypatch.setattr(addon, "installed", lambda: "START LINE")
    ran = []
    monkeypatch.setattr(addon.os, "execvpe", lambda *a: ran.append(capsys.readouterr().out))
    addon.main([str(options)])
    assert ran == ["START LINE\n"]
