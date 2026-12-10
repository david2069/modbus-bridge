# Test plan: #67, release gates G1 (HAOS VM) and G1s (standalone, desktop and phone)

Status: written on 2026-12-10, before the runs. Results in section 5.

## 1. Purpose

The siblings gate every release on two acceptance runs (franklinwh-direct-connect-bridge `docs/TEST_POLICY.md`, read 2026-12-10):

| Gate | Sibling (DC) | This bridge, before #67 | This step |
|---|---|---|---|
| G0, install smoke in CI | Docker and pip, with and without a broker | the same, plus the add-on under `docker run` (#60) | unchanged |
| G1, HAOS VM | the add-on installed fresh on a QEMU HAOS VM by `haos-qemu/acceptance.py`; a trace per run (summary, screenshots of the add-on page, its Configuration tab, the sidebar panel, the dashboard, the HA device page; add-on log; browser console; failed requests); HAOS, Core and Supervisor versions recorded | none | `tools/haos_acceptance.py`, the same VM, ports and trace; the emulator as the device instead of a wizard's mock |
| G1s, standalone | the published image and a fresh pip install, then a browser pass at desktop (1440×900) and phone (390×844) size: no console errors, no failed calls | none | `tools/standalone_acceptance.py` (pip) and `tools/browser_pass.py`: every tab at both sizes, screenshots, no sideways scroll |

The owner asked (2026-12-10) for screenshots at desktop and phone size, checking the page works and displays correctly on both.

## 2. Setup

1. The emulator (franklinwh-gateway-emulator, local checkout) on 127.0.0.1:5502, `--setup in-service --no-control`, stopped afterwards (rule 6).
2. G1s: the project `.venv` with Playwright and Google Chrome; the bridge installed by pip from GitHub into a new venv, set up by environment variables only.
3. G1: the siblings' VM (`~/dev/haos-qemu`, HAOS generic-aarch64 under QEMU, already set up by `setup_fresh.py` with Mosquitto and the MQTT integration). The VM rules: one VM at a time (Docker Desktop counts), never host port 8123, never the owner's Home Assistant, snapshots only while off. The add-on copied to `/local_apps/modbus_bridge_test` with slug `modbus_bridge_test` and `BRIDGE_REF` set to the commit under test, since the release tag does not exist yet. The VM reaches the emulator on the host as 10.0.2.2.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `browser_pass.py` against a bridge from this checkout on the emulator | At 1440×900 and 390×844: each of the six tabs is selected, draws, has no sideways page scroll; a screenshot per tab and size; no console errors; no failed calls | Any check fails, or no screenshots |
| T2 | Look at the twelve screenshots | Nothing cut off, overlapping or unreadable; wide tables scroll inside their own box | Any |
| T3 | Mutation checks: (a) a 2000 px wide element on the page; (b) a script error on load; (c) a call to a missing endpoint | (a) "no sideways scroll" fails; (b) "no console errors" fails; (c) "no failed calls" fails | They pass |
| T4 | `standalone_acceptance.py --ref main` | The install smoke checks and T1's checks pass; a trace folder with `summary.md` | Fails |
| T5 | `haos_acceptance.py` on the VM | The Supervisor builds the add-on (aarch64); the bridge answers on its port and the device polls; the sidebar panel shows the web page through ingress at both sizes; T1's checks on the add-on's port; Home Assistant has the device with values through the Supervisor's broker; no ERROR in the add-on log; HAOS, Core and Supervisor versions recorded; screenshots of the add-on page, Configuration tab, sidebar panel and device page at both sizes | Any fails |
| T6 | ruff, the full suite, `mkdocs build --strict` | Clean, all pass | Any |

## 4. Not covered

1. **The published release:** until the owner releases v0.2.0, both gates run against `main` (G1s) or a commit (G1). The gates are run again on the release.
2. **The container leg of G1s:** this bridge publishes no image; CI's install smoke runs the Docker Compose file on every pull request. Docker Desktop on this Mac answers 500.
3. **Update in place** (the siblings' `update_test.py`): there is no earlier add-on release to update from.
4. **amd64 HAOS:** the VM is aarch64; CI builds amd64 under `docker run` only.
5. **Writes from Home Assistant** and the add-on with Security on.
6. Real phones and Safari: the phone size is Chrome's mobile emulation (viewport, touch), not a device.

## 5. Results

Not run yet.
