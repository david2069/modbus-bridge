# Test plan: #17, a unique MQTT client id for the bridge device

Status: written on 2026-12-07, before the code. Results in section 5.

## 1. Purpose

Issue #17: the bridge's own Home Assistant device connects to the broker with the client id `{prefix}_bridge`, which is `modbus_bridge_bridge` for every install with the default prefix. A broker keeps one connection per client id, so two bridges on one broker knock each other off in a loop: each logs "Bridge device: MQTT broker lost" and reconnects for ever.

After the fix, as FranklinWH Modbus Bridge fixed the same bug (#118):

1. The bridge device connects as `{prefix}_bridge_<8 hex characters>`, unique to the install.
2. With `--settings DIR`, the id is saved in `DIR/mqtt-client-id` the first time and reused after restarts, so a broker that allows clients by name keeps working. An id someone put in that file is used as it is.
3. Without `--settings` (and for the separate `modbus-bridge mqtt` command), a new id is chosen at each start.
4. The id is logged at INFO when chosen.
5. Nothing Home Assistant sees changes: topics, device identifiers and entity ids stay as they are.
6. The docs say that two bridges on one broker also need different `--mqtt-prefix` values, or they share the same HA "Bridge problem" and "Bridge heartbeat" entities.

**Baseline (FranklinWH Modbus Bridge, origin/main, `src/franklinwh_bridge/publish/namespace.py:182` `ensure_client_id`, from 662a9fe, #118):** replaces the shared default `franklinwh_bridge` with `franklinwh_bridge_<secrets.token_hex(4)>`, saved in its database; a value someone set is left alone. We do the same, saved in the settings folder because this bridge has no database. Its topics and bridge device identifier stay prefix-based (`publish/bridge_device.py` `identifier()`), as ours do. Direct Connect: not checked.

## 2. Setup

The project `.venv`; the fake MQTT client and `httpx.MockTransport`, as `tests/test_bridge_device.py`. No broker, device or network.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | Start the bridge device twice without a saved id; capture the client id it connects with | Both start with `modbus_bridge_bridge_`, end in 8 hex characters, and differ | Equal, or `modbus_bridge_bridge` |
| T2 | `bridge_client_id(prefix, folder)` twice with an empty folder | First call writes `mqtt-client-id`; second returns the same id | Differs, or no file |
| T3 | The file holds an id someone set (`my-broker-acl-id`) | That id is used | Replaced |
| T4 | `run --mqtt --settings DIR`: `publisher_args` carries the saved id to the bridge device | The bridge device connects with the id in `DIR/mqtt-client-id` | Another id |
| T5 | Existing bridge device and CLI tests | Pass | Fail |
| T6 | Mutation check: make `bridge_client_id` return `{prefix}_bridge` again | T1 fails | T1 passes |
| T7 | Full suite, ruff, `mkdocs build --strict` | All pass, clean | Any failure |

## 4. Not covered

1. Two bridges against a real broker: the broker's "same client id" behaviour is MQTT standard behaviour, not tested here.
2. The device publishers' client ids (`{prefix}_{device}`, from the device's serial): already unique per device.

## 5. Results

Run on 2026-12-07. All passed.

| # | Result |
|---|---|
| T1 | Pass. Before the fix: `modbus_bridge_bridge` on every start. After: `modbus_bridge_bridge_` + 8 hex characters, different on each start. |
| T2 | Pass: the file is written on the first call and the same id is returned on the second. |
| T3 | Pass: `my-broker-acl-id` is kept. |
| T4 | Pass: the bridge device connects with the saved id; `publisher_args` writes and reuses `DIR/mqtt-client-id` (test in `tests/test_cli_q2.py`). |
| T5 | Pass. |
| T6 | Pass: with the shared id again, T1 and the `publisher_args` test fail (2 failed, 29 passed). |
| T7 | Pass: 736 passed; ruff clean; `mkdocs build --strict` clean. |

Docs: `docs/guide/home-assistant.md` (two bridges on one broker: each its own `--mqtt-prefix`), INSTALL.md "Where things are" (`mqtt-client-id`).
