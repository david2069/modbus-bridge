# Test plan: #60, the Home Assistant add-on (alignment step 4, part 2)

Status: written on 2026-12-10, before the code and its tests. Results in section 5.

## 1. Purpose

Both siblings ship a Home Assistant add-on; this bridge had none. The owner chose (2026-12-10) the slug `modbus_bridge`, built by Home Assistant from this repository at the release tag, with no image published. Baseline:

| | franklinwh-modbus-bridge 4049fa9 `addon/` | franklinwh-direct-connect-bridge c78271b | This step |
|---|---|---|---|
| Layout | `repository.yaml` at the root; `addon/config.yaml`, `build.yaml`, `Dockerfile`, `run.sh` | `config.yaml` and `repository.json` at the root, the root `Dockerfile` | MB's: `repository.yaml` and `addon/` |
| Image | built by Home Assistant; the Dockerfile installs the bridge from GitHub at the release tag (`BRIDGE_REF`) | prebuilt on GHCR | MB's (owner's choice) |
| Base | `base-python:3.12-alpine3.19` | `base-python:3.12-alpine3.20` | DC's, the newer: `3.12-alpine3.20` |
| Options to the bridge | `run.sh` (bashio) exports chosen variables | `ha_options.py`: every option `KEY` → `KEY=value`, `true`/`false` for booleans | DC's, in Python (`modbus_bridge.addon`), so it is tested without a Supervisor; the names are #58's variables |
| Broker | the Supervisor's (`hassio_api`, `mqtt:want`) | the same, or set in options | MB's: the Supervisor's; MQTT on by default, as DC (owner, 2026-10-15, for DC) |
| Web page | ingress, port optional (`8099/tcp: null`) | ingress; `<base href>` from `X-Ingress-Path` and relative paths (its #177) | ingress, port off by default; DC's `<base href>` |
| Data | `addon_config` | `/data` | `/data`, the settings folder (control log, saved settings, logs) |

Options: `device_host`, `device_port`, `unit`, `pics`, `interval`, `mqtt`, `allow_writes`, `log_level`. `pics` takes a shipped profile's name (`SM-000028`) or a path. Fixed by the add-on: listen on 0.0.0.0:8080, `--settings /data`, the shipped quirk sets. Security stays off (the default), and the ingress proxy (172.30.32.2) is on a trusted network.

## 2. Setup

The project `.venv`; temporary folders as `/data`. CI (GitHub Actions) for the image: Docker does not work on this Mac (answered 500 on 2026-12-09). The emulator on the runner (rule 6).

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `addon.environment()` on an options file with every option | `DEVICE_HOST`, `DEVICE_PORT`, `UNIT`, `INTERVAL`, `LOG_LEVEL`; `MQTT`/`ALLOW_WRITES` as `true`/`false`; the fixed `LISTEN_HOST`, `LISTEN_PORT`, `SETTINGS`, `QUIRKS` | Missing or wrong |
| T2 | `pics: SM-000028`; `pics: /config/my.json`; empty or missing | The shipped file's path; the path as given; no `PICS` | Other |
| T3 | No options file; a broken one | Stops with the file's name, exit 2 | Starts, or a traceback |
| T4 | `addon.main()` | Runs `modbus-bridge run` with that environment (exec mocked) | Other command or environment |
| T5 | `GET /ui` with `X-Ingress-Path: /api/hassio_ingress/abc` and without | `<base href="/api/hassio_ingress/abc/">`; `<base href="/">` | Missing |
| T6 | The page's paths | No absolute `/api`, `/ui` or `/docs` in it; it parses (QuickJS), a broken copy does not | An absolute path left |
| T7 | `GET /` | Redirects to `ui` (relative, so ingress keeps its prefix) | `/ui` |
| T8 | `config.yaml` against `build.yaml`, the Dockerfile and the options | slug `modbus_bridge`; every option in the schema and the converter; the Dockerfile's `BRIDGE_REF` is `v` + `version` | Any differ |
| T9 | Mutation checks: (a) booleans as Python's `True`; (b) no `<base>`; (c) a bare `pics` name not resolved | T1, T5, T2 fail | They pass |
| T10 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |
| T11 | CI job `addon`: build `addon/Dockerfile` on the HA base with `BRIDGE_REF` = the commit under test; run it with an `options.json` for the emulator (`mqtt: false`), no Supervisor | `install_smoke.py` passes (health and version, the device polls, no error in the log); `/ui` with `X-Ingress-Path` gives the base | Fails |

## 4. Not covered

1. **A real Home Assistant:** the add-on is not installed on HAOS here; the Supervisor's build, ingress panel and broker hand-over are not seen. The CI job runs the same image with `docker run`.
2. **The Supervisor's broker:** CI runs with `mqtt: false`. With `mqtt: true` the bridge asks the Supervisor, which only exists on HAOS.
3. **aarch64:** CI builds amd64 only.
4. **The add-on before the release:** `BRIDGE_REF` is the next release's tag, which does not exist until the owner releases it; until then, adding the repository in Home Assistant gives a build error.
5. **Opening port 8080 on the add-on:** Security is off, so anyone on a private network reaching the HA host can use the bridge, writes included if allowed. Off by default; said in the add-on's docs.
6. FastAPI's `/docs` page under ingress (DC fixed its schema URL too): the link works, the schema URL is not changed.

## 5. Results

Run on 2026-12-10. All passed.

| # | Result |
|---|---|
| T1 | Pass. |
| T2 | Pass; the shipped `SM-000028.json` exists at the resolved path. |
| T3 | Pass: a missing file, broken JSON and a JSON list each stop with exit 2 and the file's name. |
| T4 | Pass; the Supervisor's token is passed on (the broker lookup needs it). |
| T5 | Pass; also five odd headers (`//evil.example`, a full URL, an attribute break, a relative path, blank) are ignored, leaving `<base href="/">`. |
| T6 | Pass: no absolute `href`/`src` but the base; the script parses (QuickJS), a broken copy gives "SyntaxError: unexpected token in expression". |
| T7 | Pass. Two older tests expected `/ui` and the absolute chart path; they now expect the relative ones. |
| T8 | Pass; also every add-on option and fixed variable is an option `modbus-bridge run` reads. |
| T9 | Pass. (a) Booleans as `True`/`False`: T1 and T4 fail. (b) No `<base>`: T5 fails. (c) A bare `pics` name not resolved: T2 fails. (d) Any header starting with `/` taken: two of T5's odd headers fail. |
| T10 | Pass: 805 passed (two runs); ruff clean; 173 files formatted; `mkdocs build --strict` clean. PyYAML added to the dev extras for T8 (it came only with mkdocs). |
| T11 | Pass: CI run 48450232803, job `addon-nomqtt`. Built on `ghcr.io/home-assistant/amd64-base-python:3.12-alpine3.20`, the bridge installed with pip from GitHub at the PR's commit. `install_smoke.py`: health 200 with version 0.1.0; the device polls (ready, 422 implemented points, no error); no ERROR or traceback. The page under `X-Ingress-Path: /api/hassio_ingress/smoke` had `<base href="/api/hassio_ingress/smoke/">`; the log named the twelve variables; `modbus-bridge.db` was made in `/data`. The four existing jobs passed too. |

Not checked: the page in a browser behind a proxy that strips the ingress prefix (only the `<base>` and the relative paths were checked), and everything in section 4.
