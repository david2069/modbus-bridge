# Test plan: #74 and #76, the release-gate tools

**Change.**

1. #74: every check's detail in `tools/install_smoke.py`, `standalone_acceptance.py`, `haos_acceptance.py` and `browser_pass.py` shows the home folder as `~` (`install_smoke.public`), so a summary pasted into a public pull request carries no home path (rule 4).
2. #76, in `tools/haos_acceptance.py`:
   - Each call to Home Assistant has the client's own limit (the Supervisor's `timeout` plus 30 s). One that gets no answer fails with "no answer from Home Assistant in N s: <endpoint>". Before, the call waited for ever, which is the likely cause of the three-hour stall.
   - The whole run has a limit (`--limit`, 3600 s). Over it, the run fails a check naming the last check, writes its summary and stops.
   - At exit the add-on is stopped and **Start on boot** is turned off, so it does not start with the VM next time and poll the emulator alongside another run (rule 7).

## Setup

The repo venv. For T4 and T5: the emulator (rule 6), and for T5 the HAOS VM under its rules (CLAUDE.md), one after the other.

## Steps and pass/fail

| # | Step | Pass |
|---|---|---|
| T1 | `tests/test_haos_acceptance.py`, against a fake Home Assistant websocket | A call never answered fails with its endpoint; a run over `--limit` fails "the run finished within", writes summary.json, and its exit hook posts stop and `boot: manual`; install_smoke records the log path with `~` |
| T2 | Mutations: no per-call limit; no run limit; no exit hook; boot not set; no redaction | Each fails or hangs a T1 test |
| T3 | Full suite, ruff, mkdocs `--strict` | All pass |
| T4 | G1s from this branch | summary.md has no home path; result as before (31/31) |
| T5 | G1 from this branch | Result as before (38/38); afterwards the add-on is `stopped`, boot `manual` |

## Not covered

1. The real cause of the three-hour stall was not caught live; the per-call limit is the fix for the likeliest cause (an unanswered websocket call), not a proven one.
2. A SIGKILL of the tool skips the exit hook.

## Results
2026-12-11, branch `fix/74-76-gate-tools` (400e2b0):

1. **T1 passed:** `tests/test_haos_acceptance.py`, 3 passed.
2. **T2 passed:** no per-call limit, or no run limit: the tests hang (killed after 40 s), the bug as it was; no exit hook, or `boot` not set: `test_a_run_over_its_limit_fails_and_still_writes_the_summary` fails; no redaction: `test_summaries_show_the_home_folder_as_tilde` fails.
3. **T3 passed:** 815 passed; ruff check and format clean; mkdocs `--strict` built.
4. **T4 passed:** G1s (v0.2.0) 31/31; summary.md and summary.json hold no home path; the log check shows `~/dev/haos-qemu/results/g1s/…/bridge.log`.
5. **T5 passed:** G1 (the store add-on, v0.2.0) 38/38; no home path in the summary; afterwards the add-on was `stopped` with boot `manual`. On that VM boot, before the run, both of this bridge's add-ons stayed stopped (set to manual by hand after #70's run).
