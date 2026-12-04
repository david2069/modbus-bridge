# Test plan: the Security switch, as in Direct Connect

Status: written on 2026-12-05, before the change; cut down the same day to the environment variable and option (owner); run the same day. All passed.

## 1. Purpose

The owner asked why the web page needs a pasted token (owner, 2026-12-05). Nobody asked for one. It went against design D12.2, which says tokens are for programs and browser sessions are for people. The owner's direction: this is a test bridge, the siblings make security optional, so security is optional here and off by default. It follows the pattern Direct Connect already has.

**Baseline:** franklinwh-direct-connect-bridge 69cc898, `security.py` and `INSTALL.md` "First sign-in". User-visible behaviour only.

| | Direct Connect | modbus-bridge (this step) |
|---|---|---|
| Switch | "Security", on or off | The same: "Security", on or off |
| Default | On for a new install | **Off** (owner, 2026-12-05: a test bridge) |
| Quick start | `SECURITY=off` on the first start | `SECURITY=off` or `--security off`; off is already the default |
| With Security off | No sign-in; only the trusted networks may connect: the private ranges and loopback (10/8, 172.16/12, 192.168/16, 127/8, fc00::/7, fe80::/10, ::1); others get 403, logged once per address per 10 minutes | The same list, the same 403 and the same logging |
| With Security on | Sign-in on an HTTPS port, roles, accounts and tokens | The API token, as today; accounts come later if wanted |
| Changing it | `SECURITY` on the first start, then Settings → Admin → Security or `setup` | `SECURITY=on|off` in the environment, or `--security on|off`, which wins over `SECURITY`; read at each start (owner, 2026-12-05: "just environment variables and a CLI switch"). No switch on the web page. |
| Start log | "Security: off (SECURITY=off quick start): no sign-in on either port. Turn it on under Settings → Admin → Security." | "Security: off: no sign-in; only the trusted networks may connect (…). Turn it on with SECURITY=on or --security on." |

1. **`--security on|off`,** or `SECURITY=on|off` in the environment. The option wins over the variable. The default is `off`.
2. **`--token-file` is needed only with Security on.** Starting with Security on and no token file is refused (exit 2) with the reason. A token file given with Security off is accepted and simply not needed.
3. **Security off:**
   - Every path answers without a token, from a trusted network.
   - From any other address, 403 "not a trusted network", logged once per address per 10 minutes.
   - `/api/v1/health` always answers.
   - Who is recorded in the logs as `no sign-in (<address>)`.
4. **Security on:** as today. Every path except health and the page itself needs the token, and the page asks for it.
5. **The web page** opens straight to the devices with Security off, with no token box. It asks for the token only when the API answers 401.
6. **The MQTT publisher,** both in-process and separate, sends the token only if it has one. `--token-file` is optional for `modbus-bridge mqtt` too.
7. **Docker Compose** sets `SECURITY=on` in its `environment` and keeps its token, because its container listens on every interface.
8. **Docs:**
   - The quick start and route 2 lose the token step.
   - A short "Security" section is added to the install guide.
   - design.md D12.2 gets a note.
   - The API and web-page guides are updated.

## 2. Setup

1. The project `.venv`.
2. Live: the emulator on 127.0.0.1:5130, and the bridge on 8127. The owner's 5120 and 8080 are left alone.
3. A request from a non-trusted address is simulated in the tests. Live, the bridge only listens on 127.0.0.1.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) the default is off, and every path answers without a token from 127.0.0.1; (2) off, from 203.0.113.5: 403, health still 200, one log line per address per 10 minutes; (3) on: 401 without the token, 200 with it; (4) `--security on` without `--token-file` exits 2; `SECURITY=on` is read; `--security` wins over `SECURITY`; a bad value is refused; (5) who is `no sign-in (…)` in the logs when off; (6) the publisher sends no header without a token. Existing tests keep Security on. To check the tests can fail: make the trusted check pass every address. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | The README quick start without the token step, against the emulator | The page opens at `http://127.0.0.1:8127/` with the devices; no token box; the start log has the Security line | A token box, or no devices |
| T4 | Restart with `SECURITY=on` and `--token-file` | The page asks for the token; with it, the devices show; the start log says "Security: on" | No token asked, or devices not shown |
| T5 | Restart with `SECURITY=on --security off` | Open without a token; the option won | A token asked |
| T6 | `mkdocs build --strict`, and the links | No warning | Any |
| T7 | Rule 4: no real address, serial, name or email | None | Any |
| T8 | Stop everything | Ports 5130, 8127 and 9333 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Direct Connect's accounts, roles, HTTPS port and sign-in page. With Security on, the API token is used for now.
2. Editing the trusted networks. The list is fixed to Direct Connect's default.
4. A switch on the web page (owner, 2026-12-05: environment variable and option only).
3. **With Security off, any program on a trusted network can use the API,** including allowing writes and pausing the device. Writes still need `--settings` and "Allow writes" switched on. The docs say this plainly, as Direct Connect's do ("Anyone on them can use it, battery control included").

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15; emulator 0.3.3 on 5130; bridge on 8127; headless Chrome for T3 and T4.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `678 passed` (24 new in `tests/test_security.py`; two tests' stand-ins for `create_app` take the new argument). Checked they can fail: with every address trusted, 5 failed; put back. |
| T2 | Pass | `All checks passed!`, 125 files already formatted |
| T3 | Pass | The quick start's command with no token file: the log says "Security: off (default): no sign-in; only the trusted networks may connect (…)". `http://127.0.0.1:8127/` opened on `/ui` with the device and no token box; the API answered 200 without a token. |
| T4 | Pass | `SECURITY=on` with `--token-file`: "Security: on (SECURITY): the API token is needed"; the API answered 401 without the token; the page showed the token box; with the token, the device showed. `SECURITY=on` without a token file: "Error: Security is on (SECURITY), so --token-file is needed", exit 2. |
| T5 | Pass | `SECURITY=on --security off`: "Security: off (--security)"; the API answered 200 without a token. |
| T6 | Pass | `mkdocs build --strict`: no warning; the new "Security" section and its links resolve. |
| T7 | Pass | Only 127.0.0.1, 192.0.2.10 and the trusted-network ranges (10.0.0.0, 172.16.0.0, 192.168.0.0, 127.0.0.0) in the change; no owner address, serial, name or email. |
| T8 | Pass | Ports 5130, 8127 and 9333 free; no traceback. The owner's 5120 and 8080 untouched. |
