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

Run on 2026-12-10. Traces stay on this Mac (`~/dev/haos-qemu/results/`), not in git.

| # | Result |
|---|---|
| T1 | Pass, but one real defect: all 24 tab checks pass at both sizes; **"no console errors" fails on `/favicon.ico` 404** (the page has no icon). Filed as #68 (S4); not fixed here. |
| T2 | Pass. Looked at all twelve: nothing cut off, overlapping or unreadable. At 390 px the Settings tab's "Points that may be written" table is 421 px in a 356 px box and scrolls inside it (`overflow-x: auto`), as the Explorer's wide view does (p2u step 21). The desktop full-page shots show the sticky sidebar's background stopping at 900 px; this is how a full-page capture draws a sticky element, not seen in a browser window. |
| T3 | Pass. (a) A 2000 px element: "no sideways scroll" fails on all 12. (b) A script error: "no console errors" fails, naming it. (c) A call to a missing endpoint: "no failed calls" fails, naming the URL. **The first version missed a 500 px element at phone size**: with touch emulation Chrome widens `innerWidth` to fit the content, so the page never looked wider than the window. Now judged against the viewport set (390 px); a 500 px element fails all six phone tabs. A bridge that is not running now fails "the page draws" instead of stopping the run. |
| T4 | Pass, 30/31 (the favicon, #68): `pip install` from GitHub at `main` into a new venv, settings from environment variables only, health 200 (0.1.0), the device polls (422 points), no ERROR in the log, every tab at both sizes. A first run gave 26/31 because **the add-on on the VM was still polling the same emulator** (two clients on one server, a rule 7 slip of mine): connection resets, 503s. Re-run with the VM off: 30/31. The gate text now says to run G1 and G1s one after the other. |
| T5 | Pass after #69, 37/38 (the favicon, #68). HAOS 18.4, Core 2026.12.0, Supervisor 2026.12.0, aarch64. **The first run found an S1 defect, #69**: the add-on stops at start with "No MQTT broker", because s6 drops `SUPERVISOR_TOKEN`; fixed on its own branch (start under `with-contenv`, as franklinwh-modbus-bridge). With the fix (add-on from da1574a, `BRIDGE_REF` da1574a): the Supervisor builds it in 57 s; health 200; the device polls (422 points); the sidebar panel shows the web page through ingress at both sizes, no console errors or failed calls there; all tab checks at both sizes on the add-on's port; Home Assistant has the device and 110 entities, all with values; the broker came from the Supervisor (`core-mosquitto:1883`); no ERROR in the add-on log. Sixteen screenshots, including the add-on page, Configuration tab, sidebar panel and HA device page at both sizes. **Mutation:** the same run with main's Dockerfile (no fix) gives 5/15: health, the panel, every tab, 108 of 110 entities unavailable, the log's "Error: No MQTT broker" line and the broker check all fail. "Home Assistant has the device" still passed there, because the device stays in HA's registry from earlier runs; the entities check is the one that catches it. Changes made while running: guest port 8180, not 8101 (a sibling's add-on in the same VM holds 8101), forwarded with `hostfwd_add` through the QEMU monitor; the add-on log cut at the container's last start (the Supervisor keeps it across reinstalls, and the bridge's lines carry no time); lines starting `Error:` counted; `last_command` and `last_command_result` allowed to be `unknown` before any command (rule 8). |
| T6 | Pass: 805 passed; ruff clean, 177 files formatted; `mkdocs build --strict` clean. |

Also seen, filed and not fixed here: #70 (S3), the add-on has no `icon.png`, `logo.png` or add-on `CHANGELOG.md`, which franklinwh-modbus-bridge has. Docker Desktop was quit for the VM run (owner, 2026-12-10), and the VM's SSH host key had changed since it was rebuilt; a separate known-hosts file was used, `~/.ssh/known_hosts` unchanged.
