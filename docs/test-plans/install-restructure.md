# Test plan: INSTALL.md in the siblings' structure

Status: written on 2026-12-05, before the change; run the same day. All passed.

## 1. Purpose

The owner reviewed `README.md` and `INSTALL.md` against the sibling repos and found them divergent in structure and coverage (owner, 2026-12-05). The owner prefers our wording and layout, so we keep those and adopt the siblings' sections.

**Baseline (read on 2026-12-05, at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge 41d31ec; user-visible only):**

| | Direct Connect `INSTALL.md` | Modbus Bridge `INSTALL.md` | modbus-bridge today | modbus-bridge after |
|---|---|---|---|---|
| Opening | Which route to choose; prerequisites | A table of routes ("Pick one"); an unofficial-software notice | Date and state, then features | Date and state, a table of routes, a short unofficial notice |
| Routes | 1 add-on, 2 Docker (with "without Docker" and PyPI), 3 development | 1 add-on, 2 Docker Compose, 3 Python | Python in sections 3–4, Docker last (9) | 1 Docker Compose, 2 Python (no add-on yet) |
| Features | In `docs/` | In `docs/user/` | Sections 5–8b | Moved to `docs/guide/`, linked |
| Upgrading | Yes | Yes | No | Yes |
| Uninstalling | Inside "Reinstalling" | Yes | No | Yes |
| Troubleshooting | Yes | Yes | No | Yes |
| Where things are | Yes | No | No | Yes |

1. **`INSTALL.md`, new order:**
   1. Title, date and state, with the tested-against-an-emulator-only note.
   2. A table of routes: Docker Compose or Python, what each is best for, and where it is set up.
   3. **Unofficial software**, in a few lines of our own:
      - not made, endorsed or supported by FranklinWH or any other maker;
      - MIT, as is;
      - it can write to grid-connected equipment, though writes are off until allowed;
      - report problems here, not to the maker.
   4. What it does today and what it does not: the lists kept as they are.
   5. Prerequisites: the "What you need" list.
   6. **1. Docker Compose:** the old section 9.
   7. **2. Python:** the old sections 3 and 4, covering install, token, run and options.
   8. **Devices:** several devices, and a device that is down at start, as one section for both routes.
   9. **Try it without a device:** the old section 7.
   10. **Next steps:** links to the guide pages.
   11. **Upgrading:** Docker and Python. The settings folder and token are kept; there is nothing to migrate.
   12. **Uninstalling:** stop the bridge; delete the venv, or the containers and the folder. **The Home Assistant entities stay until removed by hand.** There is no "unpublish" command yet, so this says how to remove them, and that gap is stated plainly.
   13. **Troubleshooting:**
       - device unavailable or `ready: false`;
       - no entities in Home Assistant;
       - paused;
       - writes refused;
       - the web page keeps asking for the token;
       - port in use.
   14. **Where things are:** web page, API and its `/docs`, token, settings folder and control log, user quirks, the shipped quirk sets and PICS profiles, logs, and Docker's data folder.
2. **`docs/guide/`:** the feature sections move here, each word for word, with only headings and links changed:
   - `web-page.md`, the old section 5 with its screenshots;
   - `home-assistant.md`, section 6;
   - `api.md`, section 8;
   - `writes.md`, 8a;
   - `pause.md`, 8b.
3. **`README.md`:** the "Everything else" list points to the new places. The quick start is unchanged.
4. **No code change.**

## 2. Setup

1. A new virtual environment and `HOME` in the session scratchpad, so the owner's token file is untouched.
2. The emulator 0.3.3 on 127.0.0.1:5128, `--no-control`; the bridge's web page on 8125. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Nothing lost: every paragraph, table and code block of the old `INSTALL.md` is found in the new `INSTALL.md` or a guide page (a script compares them) | All found; only headings and links differ | Any missing |
| T2 | Route 2, Python, word for word from GitHub `main` as pushed, against the emulator | Installs; health `ok`; the device is ready | Any step fails or needs an unwritten step |
| T3 | The Upgrading command for Python, run on that install | Runs with no error; the bridge starts again with the same token and settings | Fails |
| T4 | Each Troubleshooting item and each "Where things are" row checked against the code (option names, paths, messages) | Each holds | Any wrong |
| T5 | Every relative link in `README.md`, `INSTALL.md` and `docs/guide/*.md` resolves, including anchors | All resolve | Any broken |
| T6 | Rule 4: no real IP, serial, name or email in the changed files | Only placeholders | Any found |
| T7 | `.venv/bin/pytest`, `ruff check .`, `ruff format --check .` | Unchanged: all pass | Any fails |
| T8 | Stop everything | Ports 5128 and 8125 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Route 1, Docker Compose, is not run again. Its text moves unchanged; it was tested in Q3.
2. A Home Assistant add-on route; there is none yet.
3. The uninstall steps for Home Assistant entities are checked against Home Assistant's documented behaviour, not run on a Home Assistant.

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15. `HOME` was a scratch folder; the bridge was installed from GitHub `main` at 25971a0. The install code there is the same as now; only the documents changed.

**Changed beyond moving text, found while doing it:**

1. The writes example used `--quirks src/modbus_bridge/quirk_sets`, which only works in a checkout. It now uses `"$PKG/quirk_sets"`, as route 2 does.
2. The state line no longer says "read-only", which has not been true since Q6a.
3. The comment at the top of `docker-compose.yml` pointed to "INSTALL.md section 9"; it now names "1. Docker Compose".

| # | Result | Output |
|---|---|---|
| T1 | Pass | 67 paragraphs, tables and code blocks in the old file; 57 found word for word. The other 10 differ only as intended: section numbers turned into links (6), image paths for `docs/guide/` (3), and the date and state line (1, plus the writes example above). |
| T2 | Pass | Route 2 as written, against the emulator on 5128, web page on 8125, with `--settings`: install exit 0, health `ok`, device ready. |
| T3 | Pass | "Allow writes" switched on, the bridge stopped, the upgrade command run (exit 0), the bridge started again: ready; the token still works; "Allow writes" still on, from the settings file. |
| T4 | Pass | Checked against the code: `last_error`, the 30 s retry, the publisher's "is not ready" log line, 403 without `--settings`, the token kept per browser tab (`sessionStorage`), `/app/quirk_sets` and `/app/pics_profiles` in the Dockerfile, the settings folder made on first save, and the topic names (`homeassistant/sensor/modbus_bridge_…/config`, `modbus_bridge/…`). The uninstall step now says the topic names are the defaults. |
| T5 | Pass | Every relative link and anchor in `README.md`, `INSTALL.md` and `docs/guide/*.md` resolves (0 broken). |
| T6 | Pass | Only 192.0.2.x, 127.0.0.1, 0.0.0.0 and placeholders. |
| T7 | Pass | `645 passed`; `All checks passed!`, 117 files already formatted |
| T8 | Pass | Ports 5128 and 8125 free; no traceback. The owner's 5120 and 8080 untouched. |

**Not run:** the uninstall steps for Home Assistant entities, and `--settings` in Docker Compose (the Troubleshooting line that adds it). Both are checked against the code only.
