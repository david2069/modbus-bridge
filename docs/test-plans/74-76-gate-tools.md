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
