# Test plan: a quick start in the README

Status: written on 2026-12-04, before the change; run the same day. All passed.

## 1. Purpose

The owner could not find the install guide from the GitHub front page (owner, 2026-12-04). `INSTALL.md` is at the top level, but the README links to it only in the middle of an out-of-date status line. The sibling repos put install steps on the front page: Direct Connect under "Install" and "Run it yourself", Modbus Bridge under "Before You Start" and "Installation".

1. **README "Quick start":** a short section near the top, taken from `INSTALL.md` sections 2–5. It is not a second copy of the guide; anything longer stays in `INSTALL.md`.
   1. What you need, in one list: Python 3.12+, a SunSpec Modbus TCP device, and only one Modbus client on it at a time.
   2. Install from GitHub into a virtual environment.
   3. Make the API token file.
   4. Run against one device. The example uses 192.0.2.10, plus the FranklinWH `--pics` line.
   5. Open `http://127.0.0.1:8080/ui` and paste the token.
   6. "No device? Try the emulator", pointing to `INSTALL.md` section 7.
   7. A line linking to `INSTALL.md` for Home Assistant (MQTT), several devices, writes, pause and resume, Docker, and the API.
2. **A clear link to `INSTALL.md`:** a line of its own straight under the description, as "Install guide", next to the design link.
3. **The status line brought up to date (2026-12-04):**
   - early, and tested against an emulator only;
   - it reads; it writes a short list of points through the API when allowed;
   - it serves several devices, and pauses its Modbus connection on request;
   - there is no Home Assistant control yet.
4. **No other change.** `INSTALL.md` stays as it is, apart from fixing anything the run finds wrong.

## 2. Setup

1. A new virtual environment in the session scratchpad (not the project `.venv`), Python 3.12.
2. The emulator from its own scratch environment on 127.0.0.1:5127, `--no-control`.
3. The owner's 5120 and 8080 are left alone. So the quick start is run with `--listen-port 8123`, and that is the only change from the text.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Follow the README quick start word for word in the new environment: install from GitHub (the pushed `main`), token, run against the emulator on 5127 | Installs with no error; `/api/v1/health` gives `ok`; the device is ready | Any step fails, or needs something the README does not say |
| T2 | Open `/ui` as the quick start says, in headless Chrome, and paste the token | The device and its points show | Not shown |
| T3 | Check every link in the README: the files exist in the repo, and the section numbers in `INSTALL.md` match | All resolve | Any broken |
| T4 | Check each claim in the new status line against `INSTALL.md` section 1 and the code | Each holds | Any is wrong |
| T5 | Rule 4: no real IP, serial, name or email in the change | None; 192.0.2.x and placeholders only | Any found |
| T6 | `.venv/bin/pytest`, `ruff check .`, `ruff format --check .` | Unchanged: all pass | Any fails |
| T7 | Stop the emulator, bridge and browser | Ports 5127, 8123 and 9333 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. How the README looks on github.com. It is read as plain Markdown here; the owner checks the page after the push.
2. Docker and Home Assistant steps. They stay in `INSTALL.md`, and were tested there (Q3, INSTALL.md plan).
3. Other operating systems; macOS only.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15. `HOME` was set to a scratch folder, so the quick start's `~` paths did not touch the owner's token file. The bridge was installed from GitHub `main` at 0f5dc43.

**A setup slip, not a fault in the README:** the first emulator start used a scratch environment without the emulator, so the bridge found nothing on 5127. The emulator was then installed and started as `INSTALL.md` section 7 says (the README's "No device?" link), which tested that path too. The bridge was already running and set the device up on its own retry ("set up after 3 tries"), as Q5b intends.

| # | Result | Output |
|---|---|---|
| T1 | Pass | Install from GitHub: no error, `modbus-bridge` 0.0.1. Token made as written. Run with the quick start's command, plus the `--pics` line, `--device-host 127.0.0.1 --device-port 5127`, and `--listen-port 8123`: `/api/v1/health` `{"status":"ok"}`; `unit1` ready, firmware V12R02B60D00; quirk sets `franklinwh` and `franklinwh-v12r02b60d00` applied; 451 of 453 points available. |
| T2 | Pass | `/ui` with the token pasted: "unit1 live", maker, model, firmware and the emulator's mock serial; the points by SunSpec model; no error on the page. |
| T3 | Pass | `INSTALL.md`, `docs/design.md` and `LICENSE` exist; sections 4, 6, 7, 8, 8a, 8b and 9 exist under the names the README gives; the anchor `#7-try-it-without-a-device` matches the heading "7. Try it without a device". |
| T4 | Pass | Several devices: `INSTALL.md` section 4. Writes through the API when allowed: section 1, item 7, and section 8a. Pause: item 8 and section 8b. No Home Assistant controls: "does not do", item 1. |
| T5 | Pass | The added lines have only 192.0.2.10 and 127.0.0.1, and no serial, name or email. |
| T6 | Pass | `645 passed`; `All checks passed!`, 110 files already formatted. |
| T7 | Pass | Emulator, bridge and Chrome stopped; ports 5127, 8123 and 9333 free; no traceback. The owner's 5120 and 8080 untouched. |
