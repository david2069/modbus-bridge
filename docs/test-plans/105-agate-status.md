# Test plan: 15016's label is "aGate status", not "Grid connection status" (#105)

Approved by the owner on 2026-12-14 ("accept your recommendations": the rename, and its effect on Home Assistant).

## Why

FranklinWH register 15016 was published as `grid_connection_status`, "Grid connection status". Its values include `dispatch_active` and `restarting`, so "Grid connection status: dispatch_active" does not say whether the grid is connected. The mini-fwh-dc-bridge session's test on 2026-12-14 (V12R02B65D00, one site, about 10 samples, relayed in #105) read 6 during every 17000 dispatch sample and 2 again once it ended; M704 WSet stayed 0 throughout.

## Change

| | Before | After |
|---|---|---|
| Output (API `label.…`, MQTT, HA entity) | `grid_connection_status`, "Grid connection status" | `agate_status`, "aGate status" |
| Values | restarting, on_grid, off_grid, dispatch_active | unchanged |
| Raw reading `raw.grid_status` (15016) | unchanged | unchanged (not in this item) |
| The old HA entity after an upgrade | — | removed at the first snapshot by the existing stale-entity clean-up, with its state and availability topics |

## Setup

1. Unit tests: `tests/test_franklinwh_set.py` (the rule's values and no-value case under the new name) and `tests/test_stale_entities.py` (a retained old config is removed and the new one kept).
2. End to end, on this Mac only: the emulator on 127.0.0.1:5502, a scratch MQTT broker (amqtt, in a scratch virtualenv) on 127.0.0.1:18830, and the bridge with `--mqtt`. First `main` (old name), then this branch, against the same broker. No Home Assistant, no real device.

## Steps and pass/fail

1. Unit tests pass under the new name; the old name appears nowhere in code or the quirk set except the note saying it was renamed.
2. End to end, `main`: the broker keeps a config for `…_label_grid_connection_status`.
3. End to end, this branch on the same broker: after the first snapshot, `…_label_agate_status` has a config with name "aGate status" and a state; `…_label_grid_connection_status` has no retained config, state or availability; the bridge logs "Removed stale entity … grid_connection_status".
4. Mutation check: the old name in the quirk set; the stale clean-up switched off.

## Not covered

1. A real Home Assistant: how it shows the removed entity and the new one (entity id `sensor.…_agate_status`). Automations that used the old entity must be changed by hand; the CHANGELOG says so.
2. Renaming `raw.grid_status` itself (a raw reading, disabled by default in HA).

## Results

(to be filled in)
