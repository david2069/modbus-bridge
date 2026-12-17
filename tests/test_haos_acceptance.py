"""Tests for tools/haos_acceptance.py's guards (#76), its store reload and version check (#87),
the gate tools' home-path redaction (#74), and the add-on pinned to --commit and checked (#106),
against a fake Home Assistant websocket, with git, SSH and the QEMU monitor faked. Test plans:
docs/test-plans/74-76-gate-tools.md, 87-g1-store-reload.md, 106-g1-pin.md. All values are made
up."""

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
RESOLVE, REAL_RUN = haos.resolve, haos.subprocess.run
smoke = _load("install_smoke")
SLUG = "local_example"
COMMIT = "0123456789abcdef0123456789abcdef01234567"  # made up


def fake_ha(monkeypatch, hang: set[str], calls: list) -> None:
    """Home Assistant's websocket: answers the Supervisor calls, never answers ``hang``. git,
    SSH and the QEMU monitor are faked too: ``calls`` also records ("ssh", command) and
    ("monitor", command)."""
    monkeypatch.setattr(haos, "resolve", lambda ref: COMMIT)
    monkeypatch.setattr(haos, "monitor", lambda vm, c: calls.append(("monitor", c)) or "18180")
    monkeypatch.setattr(haos, "vm_ssh", lambda vm, c, stdin=None: calls.append(("ssh", c)) or "")
    monkeypatch.setattr(
        haos.subprocess, "run", lambda *a, **k: types.SimpleNamespace(stdout=b"tar", returncode=0)
    )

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

    errors = types.SimpleNamespace(WebSocketException=type("WebSocketException", (Exception,), {}))
    fake = types.SimpleNamespace(connect=connect, exceptions=errors)
    monkeypatch.setitem(sys.modules, "websockets", fake)
    monkeypatch.setitem(sys.modules, "websockets.exceptions", errors)
    token = types.SimpleNamespace(fresh=lambda: {"access_token": "test-token-not-secret"})
    monkeypatch.setitem(sys.modules, "hatoken", token)
    play = types.ModuleType("playwright.sync_api")
    play.sync_playwright = None
    monkeypatch.setitem(sys.modules, "playwright", types.ModuleType("playwright"))
    monkeypatch.setitem(sys.modules, "playwright.sync_api", play)


def args(tmp_path: pathlib.Path, *extra: str) -> list[str]:
    return ["--vm", str(tmp_path), "--slug", SLUG, "--device", "192.0.2.1:502",
            "--commit", "HEAD", "--out", str(tmp_path / "runs"), *extra]  # fmt: skip


def test_a_call_home_assistant_never_answers_fails_with_its_name(tmp_path, monkeypatch) -> None:
    fake_ha(monkeypatch, {"/info"}, [])
    monkeypatch.setattr(haos, "SV_TIMEOUT", 0.2)
    monkeypatch.setattr(haos, "WS_SLACK", 0.2)
    monkeypatch.setattr(haos, "HA_WAIT", 0)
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
    endpoints = [c[0] for c in calls if c[0] not in ("ssh", "monitor")]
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


# #106: the add-on pinned to --commit, the commit it runs checked, the forward and the wait.


def test_commit_is_required_and_must_resolve(tmp_path, monkeypatch) -> None:
    calls: list = []
    fake_ha(monkeypatch, set(), calls)
    no_commit = [x for x in args(tmp_path) if x not in ("--commit", "HEAD")]
    with pytest.raises(SystemExit):
        haos.main(no_commit)
    # The real git, for a ref it does not know: stops before anything touches the VM.
    monkeypatch.setattr(haos, "resolve", RESOLVE)
    monkeypatch.setattr(haos.subprocess, "run", REAL_RUN)
    argv = args(tmp_path)
    argv[argv.index("HEAD")] = "no-such-ref-106"
    with pytest.raises(SystemExit, match="'no-such-ref-106': git cannot resolve"):
        haos.main(argv)
    assert calls == []


def test_resolve_names_the_full_commit() -> None:
    head = haos.subprocess.run(
        ["git", "-C", str(haos.REPO), "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    assert haos.resolve("HEAD") == head and len(head) == 40


def run_until_install(tmp_path, monkeypatch, slug: str) -> list:
    calls: list = []
    fake_ha(monkeypatch, {f"/store/addons/{slug}/install"}, calls)
    monkeypatch.setattr(haos, "SLUG", slug, raising=False)
    monkeypatch.setattr(haos.atexit, "register", lambda fn: None)
    argv = args(tmp_path, "--limit", "1")
    argv[argv.index(SLUG)] = slug
    with pytest.raises(SystemExit):
        haos.main(argv)
    return calls


def test_a_local_add_on_is_copied_in_at_the_commit(tmp_path, monkeypatch) -> None:
    calls = run_until_install(tmp_path, monkeypatch, SLUG)
    ssh = [c[1] for c in calls if c[0] == "ssh"]
    assert len(ssh) == 1
    assert "rm -rf /local_apps/example; mkdir -p /local_apps/example" in ssh[0]
    assert f"sed -i 's/^ARG BRIDGE_REF=.*/ARG BRIDGE_REF={COMMIT}/' Dockerfile" in ssh[0]
    assert f"grep -qx 'ARG BRIDGE_REF={COMMIT}' Dockerfile" in ssh[0]
    assert "slug: example/" in ssh[0] and "(test)" in ssh[0]
    # Before the store reload, so the store sees the copy (#87).
    assert calls.index(("ssh", ssh[0])) < calls.index(("/store/reload", {}))


def test_the_copy_is_addon_as_it_is_in_that_commit(monkeypatch) -> None:
    seen: list = []

    def run(cmd, **k):
        seen.append(cmd)
        return types.SimpleNamespace(stdout=b"tar bytes", returncode=0)

    monkeypatch.setattr(haos.subprocess, "run", run)
    sent: list = []
    monkeypatch.setattr(haos, "vm_ssh", lambda vm, c, stdin=None: sent.append(stdin) or "")
    haos.pin_local(pathlib.Path("/vm"), SLUG, COMMIT)
    assert seen[0][-2:] == ["archive", f"{COMMIT}:addon"]
    assert sent == [b"tar bytes"]


def test_a_store_add_on_is_not_copied(tmp_path, monkeypatch) -> None:
    calls = run_until_install(tmp_path, monkeypatch, "0123abcd_example")
    assert [c for c in calls if c[0] == "ssh"] == []


@pytest.mark.parametrize(
    ("running", "ok", "detail"),
    [
        (COMMIT, True, "asked v9 (0123456789ab), the add-on runs 0123456789ab"),
        ("fedcba98" * 5, False, "asked v9 (0123456789ab), the add-on runs fedcba98fedc"),
        ("", False, "asked v9 (0123456789ab); the add-on's install names no commit"),
        (RuntimeError("ssh: refused"), False,
         "asked v9 (0123456789ab); could not read the add-on's: ssh: refused"),
    ],
)  # fmt: skip
def test_the_add_on_must_run_the_commit_asked_for(running, ok, detail) -> None:
    assert haos.commits_match(COMMIT, "v9", running) == (ok, detail)


@pytest.mark.parametrize(
    ("answer", "commit"),
    [
        ('{"url": "https://example.invalid/x.git", "vcs_info": {"vcs": "git", '
         f'"commit_id": "{COMMIT}", "requested_revision": "v9"}}}}', COMMIT),
        ('{"url": "file:///src", "dir_info": {}}', ""),  # not installed from git
    ],
)  # fmt: skip
def test_running_commit_reads_pips_record(monkeypatch, answer, commit) -> None:
    sent: list = []
    monkeypatch.setattr(haos, "vm_ssh", lambda vm, c, stdin=None: sent.append(c) or answer)
    assert haos.running_commit(pathlib.Path("/vm"), SLUG) == commit
    assert sent[0].startswith(f"docker exec addon_{SLUG} python3 -c")
    assert "direct_url.json" in sent[0]


def test_running_commit_with_no_record_is_an_error(monkeypatch) -> None:
    monkeypatch.setattr(haos, "vm_ssh", lambda vm, c, stdin=None: "None\n")
    with pytest.raises(ValueError):
        haos.running_commit(pathlib.Path("/vm"), SLUG)


@pytest.mark.parametrize(
    ("before", "after", "added", "fails"),
    [
        ("Hub 0 ... TCP[HOST_FORWARD] 127.0.0.1 18180", None, False, False),  # already there
        ("Hub 0 ... other forwards only", "... 127.0.0.1 18180 ...", True, False),
        ("Hub 0", "Hub 0", True, True),  # the monitor did not add it
    ],
)
def test_the_port_forward(monkeypatch, before, after, added, fails) -> None:
    sent: list = []
    answers = iter([before, "", after])
    monkeypatch.setattr(haos, "monitor", lambda vm, c: sent.append(c) or next(answers))
    if fails:
        with pytest.raises(SystemExit, match="did not add the forward"):
            haos.forward_port(pathlib.Path("/vm"))
    else:
        haos.forward_port(pathlib.Path("/vm"))
    assert (f"hostfwd_add {haos.HOSTFWD}" in sent) is added
    assert haos.HOSTFWD == "tcp:127.0.0.1:18180-:8180"


def test_waits_for_home_assistant_then_names_the_error(monkeypatch) -> None:
    monkeypatch.setattr(haos.time, "sleep", lambda s: None)
    tries = iter([RuntimeError("no answer: /info"), OSError("refused"), {"supervisor": "1"}])

    def call():
        x = next(tries)
        if isinstance(x, Exception):
            raise x
        return x

    assert haos.wait_for(call, 600) == {"supervisor": "1"}

    def never():
        raise RuntimeError("no answer from Home Assistant in 90 s: /info")

    with pytest.raises(RuntimeError, match="/info"):
        haos.wait_for(never, 0)


def test_a_dropped_handshake_while_home_assistant_starts_is_waited_out(monkeypatch) -> None:
    """Seen on the VM (#106): websockets' InvalidMessage, not an OSError, during the start."""

    class Dropped(Exception):
        pass

    monkeypatch.setattr(haos.time, "sleep", lambda s: None)
    tries = iter([Dropped("did not receive a valid HTTP response"), {"supervisor": "1"}])

    def call():
        x = next(tries)
        if isinstance(x, Exception):
            raise x
        return x

    assert haos.wait_for(call, 600, (RuntimeError, Dropped)) == {"supervisor": "1"}
    with pytest.raises(Dropped):
        haos.wait_for(lambda: (_ for _ in ()).throw(Dropped("x")), 600)  # not in errors


def test_the_run_waits_out_a_dropped_handshake(tmp_path, monkeypatch) -> None:
    """The run itself (not only wait_for) retries the handshake error Home Assistant gives
    while it starts (#106)."""
    calls: list = []
    fake_ha(monkeypatch, {f"/store/addons/{SLUG}/install"}, calls)
    monkeypatch.setattr(haos.atexit, "register", lambda fn: None)
    monkeypatch.setattr(haos.time, "sleep", lambda s: None)
    ws = sys.modules["websockets"]
    real, dropped = ws.connect, [0]

    def connect(url, max_size=None):
        if not dropped[0]:
            dropped[0] = 1
            raise ws.exceptions.WebSocketException("did not receive a valid HTTP response")
        return real(url, max_size=max_size)

    monkeypatch.setattr(ws, "connect", connect)
    with pytest.raises(SystemExit):  # stops at the install, which never answers
        haos.main(args(tmp_path, "--limit", "1"))
    assert dropped[0] == 1
    assert ("/info", None) in calls
