"""Tests for tools/haos_acceptance.py's guards (#76), its store reload and version check (#87),
and the gate tools' home-path redaction (#74), against a fake Home Assistant websocket. Test
plans: docs/test-plans/74-76-gate-tools.md, 87-g1-store-reload.md. All values are made up."""

import asyncio
import contextlib
import importlib.util
import json
import pathlib
import sys
import types

import pytest

TOOLS = pathlib.Path(__file__).parent.parent / "tools"
sys.path.insert(0, str(TOOLS))


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name, TOOLS / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


haos = _load("haos_acceptance")
smoke = _load("install_smoke")
SLUG = "local_example"


def fake_ha(monkeypatch, hang: set[str], calls: list) -> None:
    """Home Assistant's websocket: answers the Supervisor calls, never answers ``hang``."""

    class Socket:
        def __init__(self) -> None:
            self.queue: asyncio.Queue = asyncio.Queue()
            self.queue.put_nowait({"type": "auth_required"})
            self.queue.put_nowait({"type": "auth_ok"})

        async def recv(self) -> str:
            return json.dumps(await self.queue.get())

        async def send(self, text: str) -> None:
            msg = json.loads(text)
            if msg.get("type") != "supervisor/api":
                return
            calls.append((msg["endpoint"], msg.get("data")))
            if msg["endpoint"] in hang:
                await asyncio.sleep(3600)
            result = {
                "/info": {"hassos": "0.0", "homeassistant": "0.0", "supervisor": "0.0"},
                "/store/addons": {
                    "addons": [{"slug": SLUG, "version_latest": "9.9.9", "installed": False}]
                },
            }.get(msg["endpoint"], {})
            self.queue.put_nowait({"id": msg["id"], "success": True, "result": result})

    @contextlib.asynccontextmanager
    async def connect(url, max_size=None):
        yield Socket()

    monkeypatch.setitem(sys.modules, "websockets", types.SimpleNamespace(connect=connect))
    token = types.SimpleNamespace(fresh=lambda: {"access_token": "test-token-not-secret"})
    monkeypatch.setitem(sys.modules, "hatoken", token)
    play = types.ModuleType("playwright.sync_api")
    play.sync_playwright = None
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", play)


def args(tmp_path: pathlib.Path, *extra: str) -> list[str]:
    return ["--vm", str(tmp_path), "--slug", SLUG, "--device", "192.0.2.1:502",
            "--out", str(tmp_path / "runs"), *extra]  # fmt: skip


def test_a_call_home_assistant_never_answers_fails_with_its_name(tmp_path, monkeypatch) -> None:
    fake_ha(monkeypatch, {"/info"}, [])
    monkeypatch.setattr(haos, "SV_TIMEOUT", 0.2)
    monkeypatch.setattr(haos, "WS_SLACK", 0.2)
    with pytest.raises(RuntimeError, match=r"no answer from Home Assistant in 0 s: /info"):
        haos.main(args(tmp_path))


def test_a_run_over_its_limit_fails_and_still_writes_the_summary(tmp_path, monkeypatch) -> None:
    calls: list = []
    fake_ha(monkeypatch, {f"/store/addons/{SLUG}/install"}, calls)
    cleanups: list = []
    monkeypatch.setattr(haos.atexit, "register", cleanups.append)
    with pytest.raises(SystemExit) as stop:
        haos.main(args(tmp_path, "--limit", "1"))
    assert stop.value.code == 1
    summary = json.loads(next((tmp_path / "runs").glob("*/summary.json")).read_text())
    assert summary["checks"][-1] == {
        "check": "the run finished within 1 s",
        "ok": False,
        "detail": "stopped after: the start",
    }
    # At exit the add-on is stopped and kept from starting with the VM (rule 7).
    assert len(cleanups) == 1
    calls.clear()
    cleanups[0]()
    assert calls == [(f"/addons/{SLUG}/stop", {}), (f"/addons/{SLUG}/options", {"boot": "manual"})]


def test_summaries_show_the_home_folder_as_tilde(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(
        smoke.pathlib.Path, "home", classmethod(lambda cls: pathlib.Path("/home/example"))
    )
    assert smoke.public("/home/example/runs/bridge.log") == "~/runs/bridge.log"
    assert smoke.public("no path here") == "no path here"
    # install_smoke's own check records the log's path: shortened in summary.json (#74).
    log = tmp_path / "bridge.log"
    log.write_text("INFO started\n")
    monkeypatch.setattr(smoke.pathlib.Path, "home", classmethod(lambda cls: tmp_path))
    smoke.main(["--base", "http://127.0.0.1:9", "--log", str(log), "--out", str(tmp_path / "s"),
                "--timeout", "1"])  # fmt: skip
    details = [c["detail"] for c in json.loads((tmp_path / "s/summary.json").read_text())["checks"]]
    assert "~/bridge.log" in details
    assert not any(str(tmp_path) in d for d in details)


def test_the_store_is_reloaded_before_it_is_read(tmp_path, monkeypatch) -> None:
    """Else a local add-on just copied in is installed under its old version (#87)."""
    calls: list = []
    fake_ha(monkeypatch, {f"/store/addons/{SLUG}/install"}, calls)
    monkeypatch.setattr(haos.atexit, "register", lambda fn: None)
    with pytest.raises(SystemExit):
        haos.main(args(tmp_path, "--limit", "1"))
    endpoints = [c[0] for c in calls]
    assert "/store/reload" in endpoints
    assert endpoints.index("/store/reload") < endpoints.index("/store/addons")


@pytest.mark.parametrize(
    ("addon", "health", "ok", "detail"),
    [
        ("9.9.9", {"version": "9.9.9"}, True, "add-on 9.9.9, health 9.9.9"),
        ("9.9.8", {"version": "9.9.9"}, False, "add-on 9.9.8, health 9.9.9"),
        ("9.9.9", "ConnectionRefusedError", False, "add-on 9.9.9, health no version"),
        ("9.9.9", {"status": "ok"}, False, "add-on 9.9.9, health no version"),
        (None, {"version": None}, False, "add-on None, health no version"),
    ],
)
def test_the_add_on_version_must_be_the_bridges(addon, health, ok, detail) -> None:
    assert haos.versions_match(addon, health) == (ok, detail)
