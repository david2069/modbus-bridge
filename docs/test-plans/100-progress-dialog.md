# Test plan: Pause, Resume and Restart show a progress dialog (#100)

Asked for by the owner on 2026-12-14, in place of the toast, as Direct Connect's command progress dialog.

## Baseline

| | Direct Connect (aa3c0c4, 2026-12-14) | Here before | Here after |
|---|---|---|---|
| After a long action | `trackCommand`: a dialog with one line per step | a toast: "Modbus client restarted" | a dialog: "Sent to the bridge", then "Waiting for the device to answer" (Resume, Restart) or "Waiting for the connection to close" (Pause) |
| Done means | the aGate's state, read back | the bridge accepted the request | the device's state from `/devices`: live (every device on the connection), or paused |
| Time limit | 120 s, then "No confirmation after …" | none | 60 s, then "Not confirmed after 60 s …", never a quiet success (rule 8) |
| While waiting | a seconds counter, a note | — | a seconds counter, and the device's state now (e.g. its last error) |
| Try again | only on the user's press | — | only on the user's press, shown when it did not work |
| Closed early | the result comes as a toast | — | the same |

The confirm before Pause and Restart (#96) stays; Resume still has none.

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_actions.py`: the bridge in this process with Settings on and a made-up mock device (`tests/test_pause_q7a.py`'s `build`), answered through Playwright routes; no network, no device.
3. A device that does not come back: its serial is changed in the mock while it runs, so a Restart finds another device and the bridge refuses it (as `test_resume_checks_the_device_again`). The limit is cut to 3 s in the page for that test.
4. The release gates' browser pass is not changed: it never presses OK against the emulator (`check_confirm`), so it cannot open this dialog.

## Steps and pass/fail

1. Restart, OK: the dialog opens titled "Restart the Modbus client"; both steps end done; the result says it answered and how long it took; no Try again; Close hides it. One POST sent.
2. Pause for 15 min, OK: the steps end done with "Waiting for the connection to close"; the result says it is paused. Resume now (no confirm): the dialog opens and ends done. Two POSTs in that order.
3. Restart while paused (made paused through the API): the first step fails, the result gives the bridge's reason ("resume it first"), Try again is shown; nothing is waited for.
4. A device that does not come back, limit 3 s: the second step fails, the result says it was not confirmed, the note shows the device's state while waiting, and Try again sends the Restart again (two POSTs) without a second confirm.
5. Closed early, limit 3 s, the same device: Close while waiting; the result then comes as an error toast that stays.
6. Escape closes the dialog when it is done.
7. Mutation check: break each part and see a test fail.

## Not covered

1. A request that hangs past the limit (the bridge itself not answering): the code aborts it at the limit and says so; no test holds a request open.
2. Several devices on one connection: the code waits for every one of them; the tests have one device.
3. The release gates, Home Assistant's ingress, real phones and Safari.

## Results

1. `tests/test_ui_nav.py` and `tests/test_ui_actions.py`: 17 passed. Restart, Pause and Resume, and the refused Restart are the three tests before, now on the dialog; a device that does not come back, and closed early, are new.
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | done on any answer (a quiet success) | does not come back; closed early |
   | the time limit reported as success | does not come back; closed early |
   | no toast when closed early | closed early |
   | Try again never shown | refused Restart; does not come back |
   | a refusal not marked on its step | refused Restart |
   | Pause waits for live instead of paused | Pause and Resume |
   | Resume with a toast, as before | Pause and Resume |

3. Full suite 838 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 9807a73 against the emulator (2026-12-14): **49/49** (unchanged: the gate never presses OK).
5. Looked at by eye against the emulator, Restart → OK: at 1440 px and 390 px both steps ticked, the result in green, no sideways scroll. The result read "in 0 s"; it now says "at once" when it took under a second.
6. G1 (the VM) not run: the page only; it runs in the next release's gate.
