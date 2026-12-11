#!/usr/bin/env python3
"""G1s, the standalone release gate (#67): a fresh pip install of the release, as a new user
gets it, checked by tools/install_smoke.py and the browser pass at desktop and phone size.

After franklinwh-direct-connect-bridge c78271b ``tools/standalone_acceptance.py`` (MIT).
Differences: this bridge has no published image yet, so only the pip leg is here (CI's
install-smoke runs the Docker Compose file on every pull request); the device is
franklinwh-gateway-emulator (rule 6), which must already be running; and the bridge is set
up by environment variables only, as a container or the add-on does it (#58).

    standalone_acceptance.py --ref v0.2.0 --version 0.2.0 --device 127.0.0.1:5502 --out results/

Security stays off (the default) and the bridge listens on 127.0.0.1 only. Each run's
evidence goes to <out>/<UTC stamp>_pip_<version>/: summary.md and summary.json, the smoke
check's answers, the bridge log, screenshots, the browser console and failed requests.
"""

from __future__ import annotations

import argparse
import datetime
import json
import pathlib
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(pathlib.Path(__file__).parent))
import browser_pass  # noqa: E402
import install_smoke  # noqa: E402

REPO = "https://github.com/david2069/modbus-bridge"
PORT = 18280


def start_pip(ref: str, work: pathlib.Path, device: str, log: pathlib.Path) -> subprocess.Popen:
    py = shutil.which("python3.12") or sys.executable
    subprocess.run([py, "-m", "venv", str(work / ".venv")], check=True)
    # --no-cache-dir: a wheel cached from an earlier run must not stand in for the download.
    subprocess.run(
        [
            str(work / ".venv/bin/pip"),
            "install",
            "--quiet",
            "--no-cache-dir",
            f"modbus-bridge @ git+{REPO}@{ref}",
        ],
        check=True,
    )
    pkg = next((work / ".venv/lib").glob("python3*/site-packages/modbus_bridge"))
    host, port = device.rsplit(":", 1)
    env = {
        "PATH": f"{work / '.venv/bin'}:/usr/bin:/bin",
        "HOME": str(work),
        "DEVICE_HOST": host,
        "DEVICE_PORT": port,
        "LISTEN_PORT": str(PORT),
        "PICS": str(pkg / "pics_profiles/SM-000028.json"),
        "QUIRKS": str(pkg / "quirk_sets"),
        "SETTINGS": str(work / "data"),
        "INTERVAL": "2",
    }
    return subprocess.Popen(
        [str(work / ".venv/bin/modbus-bridge"), "run"],
        cwd=work,
        env=env,
        stdout=log.open("w"),
        stderr=subprocess.STDOUT,
    )


def main(argv=None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ref", required=True, help="the git ref to install (the release tag)")
    ap.add_argument("--version", default="", help="the version health must report")
    ap.add_argument("--device", required=True, help="host:port of the running emulator")
    ap.add_argument("--out", required=True)
    a = ap.parse_args(argv)
    stamp = datetime.datetime.now(datetime.UTC).strftime("%Y%m%dT%H%M%SZ")
    run = pathlib.Path(a.out) / f"{stamp}_pip_{a.version or a.ref}"
    run.mkdir(parents=True)
    work = pathlib.Path(tempfile.mkdtemp(prefix="modbus-bridge-acc-"))
    checks: list[dict] = []

    def check(name, ok, detail=""):
        detail = install_smoke.public(str(detail))
        checks.append({"check": name, "ok": bool(ok), "detail": detail})
        print(("PASS " if ok else "FAIL ") + name + (f": {detail}" if detail else ""), flush=True)

    proc = None
    try:
        proc = start_pip(a.ref, work, a.device, run / "bridge.log")
        base = f"http://127.0.0.1:{PORT}"
        smoke = install_smoke.main(
            [
                "--base",
                base,
                "--version",
                a.version,
                "--log",
                str(run / "bridge.log"),
                "--out",
                str(run / "smoke"),
            ]
        )
        checks += json.loads((run / "smoke/summary.json").read_text())["checks"]
        check("install smoke checks", smoke == 0)
        browser_pass.run(base, run, check)
    finally:
        if proc is not None:
            proc.terminate()
            proc.wait(15)
        shutil.rmtree(work, ignore_errors=True)
    passed = sum(c["ok"] for c in checks)
    source = f"modbus-bridge @ git+{REPO}@{a.ref}"
    summary = {
        "install": "pip",
        "version": a.version,
        "source": source,
        "passed": passed,
        "total": len(checks),
        "checks": checks,
    }
    (run / "summary.json").write_text(json.dumps(summary, indent=1))
    md = [
        f"# Standalone acceptance: pip {a.version or a.ref}",
        "",
        f"Source: `{source}`. New install, settings from environment variables, the emulator "
        f"as the device, Security off. **{passed}/{len(checks)} checks passed.**",
        "",
        "| | Check | Detail |",
        "|---|---|---|",
    ]
    md += [
        f"| {'✅' if c['ok'] else '❌'} | {c['check']} | {c['detail'].replace('|', '/')} |"
        for c in checks
    ]
    (run / "summary.md").write_text("\n".join(md) + "\n")
    print(f"\n{passed}/{len(checks)} passed → {run}")
    return 0 if passed == len(checks) else 1


if __name__ == "__main__":
    sys.exit(main())
