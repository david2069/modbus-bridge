#!/usr/bin/env python3
"""G1, the Home Assistant OS release gate (#67): the add-on installed fresh on the HAOS test
VM, with a trace of the run.

After the siblings' shared ``haos-qemu/acceptance.py`` (fwh-tools, used by
franklinwh-direct-connect-bridge's G1, ``docs/TEST_POLICY.md`` §3): the same VM, ports, run
folder and trace (summary, screenshots, add-on log, browser console, failed requests, API
answers). This bridge has no setup wizard; instead the add-on is given the emulator as its
device in its options, and the run checks what a user of the add-on sees: the add-on page
and its Configuration tab, the sidebar panel at desktop and phone size, every tab of the
web page (tools/browser_pass.py), the device and entities in Home Assistant through the
Supervisor's broker, and the add-on log.

    haos_acceptance.py --vm ~/dev/haos-qemu --slug local_modbus_bridge_test \
        --device 10.0.2.2:5502 --out ~/dev/haos-qemu/results/runs

The VM must be running (``start.sh``) and set up (``setup_fresh.py``: a test user,
Mosquitto and the MQTT integration). 10.0.2.2 is the host as QEMU's user network shows it,
so the emulator runs on the host (rule 6). The add-on's port 8080 is opened on guest 8180,
not the siblings' 8101 (their add-ons in the same VM hold it); forward it to host 18180
first, through the QEMU monitor, without restarting the VM:

    echo 'hostfwd_add tcp:127.0.0.1:18180-:8180' | nc -U ~/dev/haos-qemu/disk/monitor.sock
 It UNINSTALLS the add-on first, so every run is a
fresh install with a fresh /data.
"""

from __future__ import annotations

import argparse
import asyncio
import atexit
import datetime
import json
import pathlib
import re
import signal
import sys
import time
import urllib.error
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import browser_pass  # noqa: E402
import install_smoke  # noqa: E402

HA = "http://127.0.0.1:18080"
BRIDGE = "http://127.0.0.1:18180"
GUEST_PORT = 8180
MANUFACTURER = "FranklinWH"  # what the emulator reports as its maker (SunSpec model 1)
# No value until the first command is sent (commands.py, last_command): `unknown` is right
# here (rule 8), so these two are not counted as missing.
S6_START = "s6-rc: info: service s6rc-oneshot-runner: starting"
NO_VALUE_YET = ("_last_command", "_last_command_result")
# The client's own limit on one call to the VM, on top of the Supervisor's `timeout`: without
# it a call Home Assistant never answers waits for ever (#76: one run stalled three hours).
WS_SLACK = 30
SV_TIMEOUT = 60  # the Supervisor's limit for a call that names none
RUN_LIMIT = 3600  # the whole run, seconds (#76); --limit changes it


def main(argv=None) -> int:  # noqa: C901, PLR0915 (one run, in order, as the siblings')
    ap = argparse.ArgumentParser()
    ap.add_argument("--vm", required=True, help="the haos-qemu folder (disk/tokens.json)")
    ap.add_argument("--slug", required=True)
    ap.add_argument("--device", required=True, help="host:port of the emulator, as the VM sees it")
    ap.add_argument("--commit", default="", help="the commit the add-on's BRIDGE_REF names")
    ap.add_argument("--out", required=True)
    ap.add_argument("--limit", type=int, default=RUN_LIMIT, help="seconds for the whole run")
    a = ap.parse_args(argv)
    sys.path.insert(0, str(pathlib.Path(a.vm).expanduser()))
    import hatoken
    import websockets
    from playwright.sync_api import sync_playwright

    async def _ws(msg: dict):
        async with websockets.connect(
            HA.replace("http", "ws") + "/api/websocket", max_size=None
        ) as w:
            await w.recv()
            await w.send(
                json.dumps({"type": "auth", "access_token": hatoken.fresh()["access_token"]})
            )
            await w.recv()
            await w.send(json.dumps({**msg, "id": 1}))
            while True:
                r = json.loads(await w.recv())
                if r.get("id") == 1:
                    if not r.get("success"):
                        raise RuntimeError(f"{msg}: {r.get('error')}")
                    return r.get("result")

    def ws(msg: dict, limit: float | None = None):
        limit = SV_TIMEOUT + WS_SLACK if limit is None else limit
        try:
            return asyncio.run(asyncio.wait_for(_ws(msg), limit))
        except TimeoutError:
            raise RuntimeError(
                f"no answer from Home Assistant in {limit:.0f} s: {msg.get('endpoint', msg)}"
            ) from None

    def sv(method: str, endpoint: str, data=None, timeout=None):
        timeout = SV_TIMEOUT if timeout is None else timeout
        m = {"type": "supervisor/api", "endpoint": endpoint, "method": method, "timeout": timeout}
        if data is not None:
            m["data"] = data
        return ws(m, timeout + WS_SLACK)

    slug = a.slug
    info = sv("get", "/info")
    # Without it the store answers from its last scan, and a local add-on just copied in is
    # installed under its old version (#87).
    sv("post", "/store/reload", {}, 300)
    store = {x["slug"]: x for x in sv("get", "/store/addons")["addons"]}
    if slug not in store:
        raise SystemExit(
            f"{slug} is not in the add-on store (copied to /local_apps? store reloaded?)"
        )
    version = store[slug]["version_latest"]
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    run = pathlib.Path(a.out).expanduser() / f"{stamp}_{slug}_{version}"
    (run / "screenshots").mkdir(parents=True)
    (run / "api").mkdir()
    checks: list[dict] = []
    notes: list[str] = []

    def check(name, ok, detail=""):
        detail = install_smoke.public(str(detail))
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    def save(name, obj):
        (run / "api" / f"{name}.json").write_text(json.dumps(obj, indent=1, default=str))

    def out_of_time(*_):
        last = checks[-1]["check"] if checks else "the start"
        check(f"the run finished within {a.limit} s", False, f"stopped after: {last}")
        finish(run, slug, version, info, checks, notes)
        raise SystemExit(1)

    signal.signal(signal.SIGALRM, out_of_time)
    signal.alarm(a.limit)

    def leave_stopped():
        """Stop the add-on and turn off Start on boot, so it does not start with the VM next
        time and poll the emulator while another run uses it (rule 7, #76)."""
        signal.alarm(0)
        for endpoint, data in (
            (f"/addons/{slug}/stop", {}),
            (f"/addons/{slug}/options", {"boot": "manual"}),
        ):
            try:
                sv("post", endpoint, data, 120)
            except (RuntimeError, OSError) as e:
                print(f"WARNING could not {endpoint}: {e}", flush=True)

    atexit.register(leave_stopped)

    # 1. A fresh install, the emulator as the device, the web port opened for the checks.
    if store[slug].get("installed"):
        sv("post", f"/addons/{slug}/uninstall", {}, 300)
        notes.append("uninstalled the previous copy for a fresh /data")
    run_start = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")  # VM and host share time
    t0 = time.time()
    try:
        sv("post", f"/store/addons/{slug}/install", {}, 1800)
        check("the Supervisor builds and installs the add-on", True, f"{time.time() - t0:.0f} s")
    except RuntimeError as e:
        check("the Supervisor builds and installs the add-on", False, str(e)[:300])
        return finish(run, slug, version, info, checks, notes)
    defaults = sv("get", f"/addons/{slug}/info")
    save(
        "addon-info-defaults",
        {k: defaults.get(k) for k in ("version", "options", "state", "ingress_url", "network")},
    )
    host, port = a.device.rsplit(":", 1)
    options = {
        **defaults["options"],
        "device_host": host,
        "device_port": int(port),
        "pics": "SM-000028",
        "interval": 2,
    }
    sv("post", f"/addons/{slug}/options", {"options": options, "network": {"8080/tcp": GUEST_PORT}})
    sv("post", f"/addons/{slug}/start", {}, 300)
    ainfo = sv("get", f"/addons/{slug}/info")
    save(
        "addon-info-started",
        {k: ainfo.get(k) for k in ("version", "options", "state", "ingress_url", "network")},
    )

    # 2. The bridge on its own port: health, the device polls, no error in the log.
    smoke = install_smoke.main(
        ["--base", BRIDGE, "--log-cmd", "true", "--out", str(run / "smoke"), "--timeout", "240"]
    )
    checks += [
        c
        for c in json.loads((run / "smoke/summary.json").read_text())["checks"]
        if "log" not in c["check"]
    ]  # the add-on log is judged below
    check(
        "install smoke checks (health, the device polls)",
        smoke == 0
        or all(c["ok"] for c in checks if c["check"].startswith(("the bridge", "the device"))),
    )
    try:
        _, health = install_smoke.http(BRIDGE, "/api/v1/health")
    except OSError as e:  # the add-on is not running: judged below, from its log
        health = f"{type(e).__name__}"
    save("health", health)
    check("the add-on's version is the bridge's", *versions_match(ainfo.get("version"), health))
    if a.commit:
        notes.append(
            f"BRIDGE_REF {a.commit}; health reports version "
            f"{(health or {}).get('version') if isinstance(health, dict) else health}"
        )

    # 3. Home Assistant's pages, at desktop and phone size, and the page through ingress.
    console: list[str] = []
    failed: list[str] = []
    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", headless=True)
        for name, w, h, mobile in browser_pass.VIEWPORTS:
            ctx = b.new_context(
                viewport={"width": w, "height": h},
                is_mobile=mobile,
                has_touch=mobile,
                timezone_id="UTC",
            )
            pg = ctx.new_page()
            pg.set_default_timeout(15000)
            pg.on(
                "console",
                lambda m, n=name: (
                    console.append(f"[{n}] {m.text} ({m.location.get('url', '')})")
                    if m.type == "error"
                    else None
                ),
            )
            pg.on("pageerror", lambda e, n=name: console.append(f"[{n}] {e}"))
            pg.on(
                "response",
                lambda r, n=name: (
                    failed.append(f"[{n}] {r.status} {r.url}")
                    if r.status >= 400 and "hassio_ingress" in r.url
                    else None
                ),
            )
            t = hatoken.fresh()
            pg.goto(HA + "/auth/authorize?response_type=code&client_id=x")
            pg.evaluate(
                "h => localStorage.setItem('hassTokens', JSON.stringify(h))",
                {
                    "access_token": t["access_token"],
                    "token_type": "Bearer",
                    "expires_in": t["expires_in"],
                    "refresh_token": t["refresh_token"],
                    "hassUrl": HA,
                    "clientId": HA + "/",
                    "expires": int(time.time() * 1000) + t["expires_in"] * 1000,
                },
            )
            for page, path, wait in (
                ("addon-page", f"/config/app/{slug}/info", 8),
                ("addon-config", f"/config/app/{slug}/config", 6),
            ):
                pg.goto(HA + path)
                time.sleep(wait)
                pg.screenshot(path=str(run / "screenshots" / f"{name}-ha-{page}.png"))
            pg.goto(HA + f"/app/{slug}")
            frame = pg.frame_locator("iframe").first
            try:
                frame.locator("#panel > *").first.wait_for(timeout=45000)
                time.sleep(4)
                drawn = frame.locator("#panel").inner_text().strip()
                check(
                    f"{name}: the sidebar panel shows the web page (ingress)",
                    bool(drawn),
                    f"{len(drawn)} characters in the dashboard",
                )
            except Exception as e:  # noqa: BLE001
                check(
                    f"{name}: the sidebar panel shows the web page (ingress)",
                    False,
                    type(e).__name__,
                )
            pg.screenshot(path=str(run / "screenshots" / f"{name}-ha-sidebar-panel.png"))
            ctx.close()
        b.close()
    check(
        "no console errors from the web page in the panel",
        not [c for c in console if "hassio_ingress" in c],
        "; ".join(console[:3]),
    )
    check("no failed calls through ingress", not failed, "; ".join(failed[:3]))
    (run / "ha-console.log").write_text("\n".join(console) + "\n")

    # 4. Every tab of the web page at desktop and phone size, on the add-on's own port.
    browser_pass.run(BRIDGE, run, check)

    # 5. Home Assistant got the device over the Supervisor's broker.
    time.sleep(10)
    devices = [
        d
        for d in ws({"type": "config/device_registry/list"}) or []
        if (d.get("manufacturer") or "") == MANUFACTURER
    ]
    save(
        "ha-devices",
        [{k: d.get(k) for k in ("id", "name", "model", "sw_version")} for d in devices],
    )
    check(
        "Home Assistant has the device (MQTT discovery through the Supervisor's broker)",
        len(devices) >= 1,
        f"{len(devices)} {MANUFACTURER} device(s)",
    )
    entities = [
        e
        for e in ws({"type": "config/entity_registry/list"}) or []
        if devices and e.get("device_id") in {d["id"] for d in devices}
    ]
    ids = {e["entity_id"] for e in entities}
    states = [s for s in ws({"type": "get_states"}) or [] if s["entity_id"] in ids]
    bad = [
        s["entity_id"]
        for s in states
        if s["state"] in ("unavailable", "unknown") and not s["entity_id"].endswith(NO_VALUE_YET)
    ]
    save("ha-entity-states", [{k: s.get(k) for k in ("entity_id", "state")} for s in states])
    check(
        "the device's entities have values",
        bool(states) and not bad,
        f"{len(states)} entities, {len(bad)} unavailable or unknown"
        + (f": {', '.join(sorted(bad)[:5])}" if bad else ""),
    )
    if devices:
        with sync_playwright() as p:
            b = p.chromium.launch(channel="chrome", headless=True)
            for name, w, h, mobile in browser_pass.VIEWPORTS:
                ctx = b.new_context(viewport={"width": w, "height": h}, is_mobile=mobile)
                pg = ctx.new_page()
                t = hatoken.fresh()
                pg.goto(HA + "/auth/authorize?response_type=code&client_id=x")
                pg.evaluate(
                    "h => localStorage.setItem('hassTokens', JSON.stringify(h))",
                    {
                        "access_token": t["access_token"],
                        "token_type": "Bearer",
                        "expires_in": t["expires_in"],
                        "refresh_token": t["refresh_token"],
                        "hassUrl": HA,
                        "clientId": HA + "/",
                        "expires": int(time.time() * 1000) + t["expires_in"] * 1000,
                    },
                )
                pg.goto(HA + f"/config/devices/device/{devices[0]['id']}")
                time.sleep(8)
                pg.screenshot(path=str(run / "screenshots" / f"{name}-ha-device-page.png"))
                ctx.close()
            b.close()

    # 6. The add-on log, this run's lines only (the Supervisor keeps it across reinstalls).
    req = urllib.request.Request(
        f"{HA}/api/hassio/addons/{slug}/logs?lines=5000",
        headers={"Authorization": "Bearer " + hatoken.fresh()["access_token"]},
    )
    try:
        raw = urllib.request.urlopen(req, timeout=30).read().decode(errors="replace")
    except urllib.error.HTTPError as e:
        raw = f"could not read the log: HTTP {e.code}"
    log = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    # The bridge's lines carry no time, so this run's lines are those after the container's
    # last start (s6's first line), not the siblings' cut by time.
    starts = [i for i, x in enumerate(log.splitlines()) if x.startswith(S6_START)]
    log = "\n".join(log.splitlines()[starts[-1] if starts else 0 :]) + "\n"
    (run / "addon.log").write_text(log)
    # "Error: ..." is how `modbus-bridge run` stops at start (a bad option, no broker).
    bad_lines = install_smoke.bad_log_lines(log) + [
        x for x in log.splitlines() if x.startswith("Error:")
    ]
    check(
        "no ERROR or Traceback in the add-on log",
        not bad_lines,
        f"{len(bad_lines)}: {bad_lines[0][:160]}" if bad_lines else "",
    )
    broker = [x for x in log.splitlines() if "MQTT broker:" in x]
    check(
        "the bridge took the broker from the Supervisor",
        bool(broker) and broker[-1].endswith("from the Home Assistant Supervisor"),
        broker[-1][broker[-1].find("MQTT broker:") :][:160] if broker else "no broker line",
    )
    notes.append(f"{len(starts)} container start(s) in the Supervisor's log; this run's is judged")
    notes.append(f"run started {run_start} (VM time)")
    return finish(run, slug, version, info, checks, notes)


def versions_match(addon_version, health) -> tuple[bool, str]:
    """The installed add-on's version against the one the bridge inside reports (#87).
    A bridge that gave no health answer has no version: that is a FAIL, not a match."""
    bridge = health.get("version") if isinstance(health, dict) else None
    detail = f"add-on {addon_version}, health {bridge if bridge else 'no version'}"
    return bool(addon_version) and addon_version == bridge, detail


def finish(run, slug, version, info, checks, notes) -> int:
    passed = sum(c["ok"] for c in checks)
    meta = {
        "run": run.name,
        "addon_slug": slug,
        "addon_version": version,
        "haos": info.get("hassos"),
        "core": info.get("homeassistant"),
        "supervisor": info.get("supervisor"),
        "arch": info.get("arch"),
        "passed": passed,
        "total": len(checks),
        "notes": notes,
        "checks": checks,
    }
    (run / "summary.json").write_text(json.dumps(meta, indent=1))
    md = [
        f"# G1 acceptance run {run.name}",
        "",
        f"Add-on **{version}** (`{slug}`) · HAOS {meta['haos']} · Core {meta['core']} · "
        f"Supervisor {meta['supervisor']} · {meta['arch']}",
        f"Fresh install, the emulator as the device. **{passed}/{len(checks)} checks passed.**",
        "",
        "| | Check | Detail |",
        "|---|---|---|",
    ]
    md += [
        f"| {'✅' if c['ok'] else '❌'} | {c['check']} | {c['detail'].replace('|', '/')} |"
        for c in checks
    ]
    md += [
        "",
        "Notes: " + ("; ".join(notes) or "none"),
        "",
        "Trace: `screenshots/`, `addon.log`, `browser-console.log`, `http-failures.log`, "
        "`ha-console.log`, `api/`",
    ]
    (run / "summary.md").write_text("\n".join(md) + "\n")
    print(f"\n{passed}/{len(checks)} passed → {run}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
