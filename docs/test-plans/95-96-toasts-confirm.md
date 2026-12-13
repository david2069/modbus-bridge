# Test plan: action results in the corner, and a confirm dialog (#96, fixes #95)

Step 6, item G of the UI alignment.

## Baseline

| | Direct Connect (61af296, 2026-12-13) | Here before | Here after |
|---|---|---|---|
| A finished action | a toast, gone after 4 s | nothing on success; a failure in the red banner | a message in the corner: success goes after 4 s, an error stays until closed |
| A failed action | an error toast | the banner, hidden by the next refresh (#95), and saying the values are not live | an error message in the corner; the page is not marked stale |
| Before an action | `confirmDialog`: styled, Cancel, Escape or a click outside cancels | none | the same, before Allow writes changes, Pause (each) and Restart; Resume needs none |
| A failed refresh | banner | banner | banner (unchanged) |

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_actions.py`: the page in Chrome, answered by the app in this process with Settings on (`tests/test_pause_q7a.py` `build`, mock device), through Playwright routes. No network, no device.
3. The gates' browser pass gets one safe check (`check_confirm`): Restart opens the dialog, Escape closes it and nothing is sent. It never presses OK against the emulator. G1s goes from 47 to 48 checks and G1 from 55 to 56.

## Steps and pass/fail

1. Restart: the dialog opens; **Cancel**, **Escape** and a click outside each close it and send nothing. **OK** sends the restart and shows "Modbus client restarted" in the corner, gone after about 4 s.
2. Restart while paused: the bridge refuses (409, "resume it first"). The error shows in the corner and is still there after a refresh; the red banner is hidden; the page is not greyed. **×** closes it.
3. Pause for 15 min: dialog, OK, the client is paused, a success message. Resume now: no dialog, sent, a success message.
4. Pause until with no time: an error message, nothing sent.
5. Allow writes: ticking the box opens the dialog; Cancel leaves it unticked and sends nothing; OK turns it on and shows a success message.
6. A failed refresh still uses the banner (existing tests).
7. Mutation check: break each part and see a test fail.

## Not covered

1. Log export failures: the same `toast` call; no test makes an export fail.
2. Real phones and Safari; screen readers (the corner uses `role="status"`, errors `role="alert"`, the dialog `role="dialog"` with `aria-modal`, not checked with a reader).

## Results

1. `tests/test_ui_actions.py`: 6 passed (steps 1–5 and the gate's check run against the in-process bridge: nothing sent, the client not paused).
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | a client failure back in the banner (#95 as it was) | a failed action stays in view |
   | errors go after 4 s too | a failed action stays in view |
   | a success never goes | Restart asks first |
   | Restart without asking | Restart asks first; a failed action stays in view; the gate check |
   | Escape does not cancel | Restart asks first; the gate check |
   | a click outside does not cancel | Restart asks first |
   | Allow writes without asking | Allow writes asks first |
   | Cancel leaves the box ticked | Allow writes asks first |
   | Resume asks too | Pause asks first, Resume does not |
   | no success message | Restart asks first; Pause asks first |

3. Full suite 834 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 00396fd against the emulator (2026-12-13): **48/48**, including "confirm dialog: Restart asks, Escape cancels, nothing sent".
5. By eye, against the emulator (Restart opened and closed with Escape, Pause until with no time; nothing sent): at 1440 px dark, the dialog centred over the dimmed page and the error in the bottom right; at 390 px light, the dialog fits, the error sits above the bottom bar, no sideways scroll.
6. G1 (the VM) not run: the page only; it runs in the next release's gate.
