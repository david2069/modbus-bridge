# Test plan: first-run fixes from the owner's own install

Status: written on 2026-12-05, before the change; run the same day. All passed.

## 1. Purpose

The owner followed the README quick start on their own Mac against a real aGate (owner, 2026-12-05) and found:

1. `http://127.0.0.1:8080/` answers `{"detail":"Not Found"}`; only `/ui` shows the page.
2. The start-up output is a wall of text: one INFO line per quirk, constant, rule, reading and write quirk, each with its full source, plus the Modbus library's own lines and uvicorn's request log. The owner did not ask for it.
3. With the wrong address, "could not connect to …:502" did not say what to check.
4. The install guide does not ask for the device's details up front, or say to check the address and port before the first run.

The owner said yes to these fixes, and to the summary log as the default (owner, 2026-12-05):

1. **The bare address opens the web page:** `GET /` redirects to `/ui`.
2. **A short start-up log by default:**
   - One INFO line per device when it is set up: maker, model, firmware and serial; the quirk sets that apply; how many quirks are active; and those switched off by id. It points to the web page's Quirks tab, the API, and `--log-level debug` for the full detail.
   - Each quirk's own line, with its reason and source, moves to DEBUG. It is still on the Quirks tab and in `/api/v1/devices/{id}/quirks`, so rule 9 (visible, with its source, can be switched off) still holds.
   - The Modbus library's INFO lines and uvicorn's request log show only at `--log-level debug`. Their warnings and errors always show.
   - One INFO line gives the web page's address: "Web page: http://127.0.0.1:8080/ui".
   - **`--log-level`** takes `debug`, `info` (the default) or `warning`. It applies to `run` and `mqtt`.
3. **"Could not connect" says what to check:** "check the address and port (`ping <host>`, `nc -vz <host> <port>`), that Modbus TCP is turned on in the device, and that no other Modbus client is connected".
4. **The install guide:**
   - **Prerequisites** become a table: the device's address, port (502 unless the device says otherwise; then change `--device-port`), unit id, Modbus TCP turned on, and no other Modbus client connected. Plus the computer's needs: Python 3.12, and a broker for Home Assistant.
   - **Before the first run** has three checks: `ping <address>`, then `nc -vz <address> 502`, which must say "succeeded", and only then start the bridge.
   - The README quick start points to these checks.
   - The guide and README say the bare address opens the page.
   - Troubleshooting shows the new "could not connect" text.

**Baseline (user-visible only):**
- Modbus Bridge's `README.md` (not its INSTALL.md; corrected 2026-12-09) has a "Pre-flight Checklist" (Before You Start); it serves its UI at the bare address.
- Direct Connect also serves its UI at the bare address, and lists prerequisites as a short list.
- Neither lists every quirk at start.

## 2. Setup

1. The project `.venv`.
2. Live: the emulator on 127.0.0.1:5129, and the bridge on 8126. The owner's 5120 and 8080 are left alone. A scratch `HOME` for the guide's commands.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) `GET /` redirects to `/ui`, without the token; (2) at the default level, a device's set-up logs one summary line naming the sets, the count of active quirks and those switched off; no per-quirk line; (3) at DEBUG, each quirk's line with its source is there; (4) the "could not connect" log line has the hint; (5) `--log-level` is accepted by `run` and `mqtt`, and a bad value is refused. To check the tests can fail: log a quirk line at INFO again. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | The bridge against the emulator, default level; count the lines up to "Web page: …" | At most about 10 lines; no quirk source text; no `tmodbus` INFO line; no request lines | More, or quirk sources at INFO |
| T4 | Same with `--log-level debug` | The quirk lines with sources, the `tmodbus` lines and the request lines are back | Missing |
| T5 | Start against a closed port (127.0.0.1:5199) | The warning says what to check; the bridge keeps running and tries again | No hint, or it stops |
| T6 | Open `http://127.0.0.1:8126/` in headless Chrome | Lands on `/ui` and shows the page | 404, or no page |
| T7 | The guide's new checks, word for word: `ping 127.0.0.1`, `nc -vz 127.0.0.1 5129` (open) and `nc -vz 127.0.0.1 5199` (closed) | The guide's described results match what each prints | They differ |
| T8 | Links and the docs site: `mkdocs build --strict` | No warning | Any |
| T9 | Rule 4: no real IP, serial, name or email in the change; the owner's address from the session is not used | None | Any |
| T10 | Stop everything | Ports 5129 and 8126 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. The owner's real aGate. The owner runs the guide there again after the push.
2. **The two findings from the owner's run.** The grid status read 8, which our table does not know, so that label shows no value. And a "Status" read 0, which SunSpec does not name. Each needs a source before it goes into the quirk data; they are a separate step.
3. Windows and Linux. `ping` and `nc` are shown as on macOS and Linux.

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15; emulator 0.3.3 on 5129; bridge on 8126; headless Chrome for T6.

**Found while running, and changed:**

1. On macOS, `nc -w 3` does not limit the connect time: against an address with nothing behind it, `nc` hung for longer than 30 s. `nc -G 3` gave up after 3 s ("Operation timed out"). The guide gives `-G 3` for macOS and `-w 3` for Linux.
2. The new hint also reaches the API's `last_error`, so one Q5b test now checks the start of the text.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `654 passed` (9 new in `tests/test_first_run.py`). Checked they can fail: with one quirk line put back at INFO, 1 failed; put back. |
| T2 | Pass | `All checks passed!`, 122 files already formatted |
| T3 | Pass | Default level: 11 lines up to "Web page: http://127.0.0.1:8126/ui", against about 55 before. One device line: "FranklinWH aGate X …, firmware V12R02B60D00; quirk sets franklinwh, franklinwh-v12r02b60d00 apply; 43 quirks active. Details: the web page's Quirks tab, /api/v1/devices/unit1/quirks, or --log-level debug". No quirk source, no `tmodbus` line, no request line. The rest are warnings and the device's own notes (PICS differences, a value SunSpec does not name). |
| T4 | Pass | `--log-level debug`: 45 quirk lines with their sources, the `tmodbus` lines and the request lines ("GET / … 307") are back. |
| T5 | Pass | Port 5199 (closed): "could not connect to 127.0.0.1:5199 (check the address and port with `ping` and `nc -vz <address> <port>`, that Modbus TCP is turned on in the device, and that no other Modbus client is connected); the bridge carries on and tries it again every 30 s". Health stayed `ok`. |
| T6 | Pass | `http://127.0.0.1:8126/` landed on `/ui`; with the token, the device and its points showed. |
| T7 | Pass | `ping -c 2 127.0.0.1`: 0.0% packet loss. `nc -vz 127.0.0.1 5129`: "succeeded!". `nc -vz 127.0.0.1 5199`: "Connection refused". A TEST-NET address with `-G 3`: "Operation timed out" after 3 s; `ping`: "100.0% packet loss". Each matches what the guide says. |
| T8 | Pass | `mkdocs build --strict`: no warning; the anchors for "Prerequisites" and "Before the first run" resolve from Home and Install. |
| T9 | Pass | Only 127.0.0.1 and 192.0.2.x in the change; the owner's address from the session is not used anywhere. |
| T10 | Pass | Ports 5129, 8126 and 9333 free; no traceback. The owner's 5120 and 8080 untouched. |
