# Test plan: Q3, Docker

Status: written on 2026-12-04, before the code; run the same day, all passed. Results are in section 5.

## 1. Purpose

Queue step Q3 (design.md, "Queue Q1–Q6"): one image and a compose example, so the bridge runs as a service that starts again by itself.

1. **`Dockerfile`:**
   - Based on `python:3.12-slim`; installs the package, then removes the source.
   - Runs as a non-root user, `bridge` (uid 10001).
   - `ENTRYPOINT ["modbus-bridge"]`, so the compose `command` is `run …`, and `mqtt` and `version` work too.
   - The shipped quirk sets and PICS profiles are at `/app/quirk_sets` and `/app/pics_profiles`.
   - A `/data` folder holds the token, the MQTT password file and user quirks.
   - Exposes port 8080.
   - The health check reads `/api/v1/health` on 127.0.0.1:8080, which does no device I/O.
2. **`.dockerignore`:** an allow-list. Only `pyproject.toml`, `README.md`, `LICENSE`, `THIRD_PARTY_NOTICES.md` and `src/` reach the build, so local files never go into an image.
3. **`docker-compose.yml`:**
   - The bridge with `--mqtt`, plus `eclipse-mosquitto:2` with a login.
   - `restart: unless-stopped`.
   - The API is published on the host's 127.0.0.1 only, as it is plain HTTP.
   - The device address is a placeholder, 192.0.2.10.
   - `docker/mosquitto.conf` sets the broker: a login required, no anonymous connections.
4. `INSTALL.md` gets a Docker section.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge d852dc1):**

| | Direct Connect | Modbus Bridge | modbus-bridge (Q3) |
|---|---|---|---|
| Base image | `python:3.12-slim` by default; the HA base image through `BUILD_FROM` for the add-on (corrected 2026-12-09) | `python:3.12-slim` | `python:3.12-slim`, as Modbus Bridge |
| User | root | root | `bridge`, uid 10001: it needs no root, and a smaller risk if the API is ever broken into |
| Data | `./data:/data` | `/data` volume | `./data/bridge:/data` |
| Health check | `/api/live` every 30 s | `/api/status` every 30 s | `/api/v1/health` every 30 s, no device I/O |
| Compose broker | none | `eclipse-mosquitto:2` | `eclipse-mosquitto:2`, with a login |
| Settings | environment variables | environment variables and a file | command options, as the bridge reads options; secrets stay in files, never in the environment |
| Restart | `unless-stopped` | `unless-stopped` | `unless-stopped` |

## 2. Setup

1. Podman 6.0.1 on this Mac, with its own VM; it runs the same `Dockerfile` and compose file. Docker itself is not installed. `podman-compose` in a scratch environment for the compose steps. The VM is stopped again afterwards, as found.
2. A scratch test compose file in the scratchpad, not in the repo. It uses the repo's `Dockerfile` and `docker/mosquitto.conf`, and adds the emulator as a container (`franklinwh-gateway-emulator` from PyPI, `--no-control`) on the compose network. The bridge reads only that emulator. Host ports: API 127.0.0.1:8121, broker 127.0.0.1:1886. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Build the image | Builds; `modbus-bridge version` in it prints 0.0.1; `id` gives uid 10001; `/app/quirk_sets` and `/app/pics_profiles` hold the shipped files; no `tests`, `docs`, `.venv` or `.git` in the image | Any not met |
| T2 | `podman-compose config` on the repo's `docker-compose.yml` | Valid; API port bound to 127.0.0.1 | Invalid, or the API on all addresses |
| T3 | The test compose up (emulator, broker with login, bridge with `--mqtt`) | Within 90 s: the container is `healthy`; the API answers with the token on 127.0.0.1:8121; the broker holds the device's configs, with `origin`, and availability `online` | Any not met |
| T4 | Stop the bridge container (`stop`, which sends SIGTERM) | Availability `offline`; it stops within 10 s; no traceback | Hangs, or no offline |
| T5 | Start it again | Healthy again and `online` | Not |
| T6 | Health without the device: stop the emulator | The health check stays `healthy` (no device I/O); the device's values go unavailable, as without Docker | Unhealthy, or values kept |
| T7 | Down; check ports and the VM | Containers and the test network removed; ports 8121 and 1886 free; the Podman VM stopped as found; owner's 5120 and 8080 untouched | Any left |
| T8 | `.venv/bin/pytest`, `ruff check .`, `ruff format --check .` | All pass; nothing else changed | Any fails |

## 4. Not covered

1. Docker Desktop or Docker Engine themselves; Podman runs the same files. Users of Docker run the same commands with `docker compose`.
2. Images for other CPU types and a published image; built locally only (arm64 here). The add-on's aarch64 and amd64 images come in Q4.
3. Bind-mount ownership on a Linux host (the uid 10001 user must be able to read `./data/bridge`). `INSTALL.md` gives the `chown`; Podman on macOS maps users differently.
4. TLS for the compose broker.

## 5. Results

Run on 2026-12-04 on macOS (arm64), Podman 6.0.1 (rootless VM), podman-compose 1.6.0, `eclipse-mosquitto:2`, emulator `franklinwh-gateway-emulator==0.3.3` from PyPI with profile `agate-v12r02b60d00-candidate`.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `modbus-bridge 0.0.1`; `uid=10001(bridge) gid=10001(bridge)`; `/app/quirk_sets` has the 4 shipped sets, `/app/pics_profiles` has `SM-000028.json`; no `src`, `tests`, `docs`, `.git` or `.venv` in `/app`. **Found and fixed:** the first build gave the group id 999; it is now 10001 like the user, so a host `chown 10001:10001` matches. **Seen:** Podman keeps the health check only when it builds in Docker format (`podman build --format docker`); Docker always does. |
| T2 | Pass | `podman-compose config` valid; the API is published as `127.0.0.1:8080:8080`. |
| T3 | Pass | Healthy after about 15 s. API with the token: 200; without: 401. The broker holds 453 configs (108 enabled by default), each with `origin` = modbus-bridge 0.0.1; availability `online`. The log shows "MQTT broker: mosquitto:1883, as 'bridge', no TLS, from options" and "Snapshot: 453 points, 1358 messages". A connection to the broker without a login: `[code:135] Not authorized`. Mosquitto delivered each config once, so the doubles seen in Q1 came from the amqtt test broker. |
| T4 | Pass | `stop`: under 1 s, exit code 0 (the bridge is process 1 in the container), "Device marked offline" in the log, availability `offline`, no traceback. |
| T5 | Pass | Started again: `healthy`, availability `online`. |
| T6 | Pass | Emulator stopped: the health check stays `healthy`; values went from 451 of 453 points to 0, and the log warns "could not connect to emulator:5502". |
| T7 | Pass | Compose down: containers and the `q3_default` network removed. The test images and my two earlier builds removed; the base images `python:3.12-slim` and `eclipse-mosquitto:2` kept as cache. Ports 8121 and 1886 free. The Podman VM stopped, as found. The owner's 5120 and 8080 untouched. |
| T8 | Pass | `551 passed`; `All checks passed!`; 99 files already formatted. |

Health checks: Podman runs them by a timer in its VM; to save time the test also ran `podman healthcheck run` by hand, which runs the same check.

`INSTALL.md`: new section 9, Docker; "does not do" item 6 changed to "no published image and no systemd service".
