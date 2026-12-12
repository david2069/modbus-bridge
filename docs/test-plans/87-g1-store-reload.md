# Test plan: #87, G1 installs from a fresh store scan and checks the add-on's version

**Change** in `tools/haos_acceptance.py`:

1. Before reading the add-on store, the tool sends `POST /store/reload`. The Supervisor then rescans `/local_apps`, and a local add-on just copied in is installed under its new version, not the one from the last scan.
2. A new check, "the add-on's version is the bridge's": the installed add-on's version (`/addons/<slug>/info`) must equal the version `api/v1/health` reports. A bridge with no health answer has no version, so the check fails rather than matching. G1 goes from 50 checks to 51.

## Setup

The repo venv. For T4: the emulator (rule 6) and the HAOS VM under its rules (CLAUDE.md), with nothing else polling the emulator (rule 7).

## Steps and pass/fail

| # | Step | Pass |
|---|---|---|
| T1 | `tests/test_haos_acceptance.py`, against the fake Home Assistant websocket | `/store/reload` is sent before `/store/addons` is read |
| T2 | `versions_match` | equal versions pass; different versions, no health answer, health without a version and no add-on version each fail, and the detail names both |
| T3 | Mutations: drop the reload; make the check always pass | Each fails a T1 or T2 test |
| T4 | Full suite, ruff, mkdocs `--strict` | All pass |
| T5 | G1 from this branch, after the local copy is changed to a new version without a manual reload | The run folder and summary name the new version; 51/51 |

## Not covered

1. G1s is untouched (no add-on store there), so it is not rerun.
2. The tool still names the run folder from the store's `version_latest`; after the reload that is the copied-in version, and the new check catches any remaining mismatch.

## Results

1. T1, T2: `tests/test_haos_acceptance.py` 9 passed (3 before, plus 1 reload test and 5 version cases).
2. T3, mutation check, each alone, the tool restored after:

   | Broken | Failed |
   |---|---|
   | no `/store/reload` | the store is reloaded before it is read |
   | version check always passes | 4 of the 5 version cases (all but the match) |

3. T4: full suite 825 passed; ruff clean, 204 files formatted; mkdocs `--strict` built.
4. T5 (G1 on the VM, 2026-12-13, HAOS VM, the emulator as the device, BRIDGE_REF 90753f1):
   - The stale case set up first: the local copy set to 0.2.9 and the store reloaded by hand, then the branch copied in as 0.3.0 with no reload. The store still listed 0.2.9.
   - G1 then reloaded the store itself: run folder `…_local_modbus_bridge_test_0.3.0`, "the add-on's version is the bridge's: add-on 0.3.0, health 0.3.0". **51/51 passed.**
   - "FAIL the log was captured" printed during the run is install_smoke's own check, which G1 drops (as before).
   - Afterwards the add-on was `stopped`, boot `manual`; the VM was shut down and the emulator stopped.
