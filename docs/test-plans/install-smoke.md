# Test plan: install smoke test in CI (#48)

Status: written on 2026-12-09, before the code. Results in section 5.

## 1. Purpose

Both sibling bridges run `.github/workflows/install-smoke.yml` on every pull request, push to `main` and `v*` tag: franklinwh-direct-connect-bridge c6a577c and franklinwh-modbus-bridge c7059a3, after the shared fwh-tools "install-smoke" spec. This repo runs none. After this step:

1. `tools/install_smoke.py` checks a running install. It follows the siblings' script; only its `BRIDGE` values and the device check differ.
   - **Same as the siblings:** health answers with the version under test; with MQTT, the bridge's own discovery configs are retained; no `ERROR` or traceback in the log.
   - **Different:** this bridge takes its device on the command line, not through the API. So instead of "a mock gateway can be added", the check is that the configured device is ready, polling with no error, and has implemented points.
   - **Different:** this bridge publishes its devices to Home Assistant; it has no "mock is never published" rule. So with MQTT, the device's discovery configs must be retained, not absent.
2. `.github/workflows/install-smoke.yml` runs four jobs, with the siblings' names:
   - `docker-mqtt`: INSTALL.md route 1 as written: data folders, token, broker user, `docker compose up -d --build`. The one difference: the device address is the emulator's, not `192.0.2.10`.
   - `docker-nomqtt`: the same image with `docker run` and no broker.
   - `python-mqtt` and `python-nomqtt`: route 2, `pip install` from a clean export into a fresh venv, with and without a broker.
3. The device is always the public franklinwh-gateway-emulator 0.3.3 on the runner (rule 6), as INSTALL.md's "Try it without a device" starts it. Never a real device.
4. `GET /api/v1/health` also returns `version`, as both siblings' health checks do, so the smoke test can check the version under test.

## 2. Setup

The project `.venv`; franklinwh-gateway-emulator 0.3.3 in a scratch venv on its own port, stopped afterwards (rule 6). Docker on this Mac for the Docker routes and for a Mosquitto broker, if the daemon runs. GitHub Actions on the PR for all four jobs.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Unit test: `GET /api/v1/health` | `{"status": "ok", "version": <package version>}`, no token needed | Field missing or token needed |
| T2 | Unit tests for the checker's pure parts: bad log lines, missing bridge configs, device discovery topics | Each found or not as expected | Any wrong |
| T3 | Locally, route 2 without a broker: emulator on 127.0.0.1:5502, pip install from `git archive` into a fresh venv, `modbus-bridge run`, then the checker | All checks pass | Any check fails |
| T4 | T3 with a deliberate fault: the bridge pointed at a port with no device | "the device polls" fails, exit 1 | Passes |
| T5 | Locally, Docker routes and MQTT, if Docker runs here | All checks pass | Any check fails |
| T6 | The four CI jobs on the PR | All green | Any red |
| T7 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. A real device: emulator only (rule 6).
2. Home Assistant itself: the checker only sees retained discovery configs on the broker, not entities in HA.
3. The HAOS add-on: it does not exist yet (alignment step 4).
4. Releases and tags: the workflow runs on `v*` tags, but there is no release flow yet. That is the second part of alignment step 3.
5. Security on with the Python route: the Docker Compose route covers it with the token; the Python route runs with Security off, the default.

## 5. Results

Run on 2026-12-09.

| # | Result |
|---|---|
| T1 | Pass: `{"status": "ok", "version": "0.0.1"}`, no token. Mutation: without `version`, `test_health_reports_the_version` fails. |
| T2 | Pass: 4 tests. Mutation: with `last_error` ignored in `device_polls`, `test_device_polls` fails. |
| T3 | Pass, 4/4: health with version 0.0.1; the device polls (ready, 422 implemented points, no error); log captured; no ERROR or traceback. Emulator on 127.0.0.1:5502, bridge on 8090, both stopped afterwards. |
| T4 | Pass: with the device port empty, "the device polls" fails with the connection error, exit 1. |
| T5 | Not run: Docker on this Mac answered 500 to `docker info`, and there is no local broker. The Docker and MQTT routes are covered by T6 only. |
| T6 | First run: docker-nomqtt and python-nomqtt passed; docker-mqtt and python-mqtt failed "the device's discovery configs are retained": 0 found, although 455 topics were retained. The checker matched topics on `--device-id` (`unit1`); the publisher keys them on the serial's slug (`mqtt_publisher.py` line 197). Fixed in the checker, with a test against the publisher's own `slug`; the fixed match finds 453 of that run's 455 topics (the other 2 are the bridge's own). Second run: all four jobs passed (6/6 with a broker, 4/4 without). |
| T7 | Pass: 741 passed; ruff clean; 156 files formatted; `mkdocs build --strict` clean. |
