# Test plan: (?) help tips instead of explanation lines in Settings (#98)

Step 6, item H of the UI alignment.

## Baseline

| | Direct Connect (61af296, 2026-12-13) | Here before | Here after |
|---|---|---|---|
| Explanations | behind a (?) (`partials/help.html`): hover opens on a device with a mouse, a tap toggles, a tap outside closes | always shown as small text under each setting | behind a (?), the same behaviour, and Escape closes |
| On a phone | the tip is a strip above the bottom bar | — | the same |
| Which | many cards | — | Allow writes, MQTT, Navigation, Theme (moved); Modbus client (new, from `docs/guide/pause.md`) |
| A redraw | — (Alpine keeps state) | — | the open tip stays open when the Settings tab redraws at a refresh |

Status lines ("Now …", "Shares its connection with …") and the "start the bridge with --settings / --mqtt" notes stay in view. No text is removed.

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_actions.py` (Settings on, so Allow writes and the Modbus client can change) and `tests/test_ui_nav.py`: the page in Chrome against the app in this process, through Playwright routes; no network, no device.
3. The gates' browser pass gets `check_help` (Settings → This browser, read only), so G1s goes from 48 checks to 49 and G1 from 56 to 57.

## Steps and pass/fail

1. Desktop (1440 px, a mouse): the Navigation explanation is not shown; hovering its (?) shows it; moving away hides it. A click while hovering keeps it open after the mouse leaves; a click outside closes it.
2. Phone (390 px, touch): a tap on (?) shows the tip as a strip inside the screen, above the bottom bar; a second tap hides it; Escape closes it.
3. An open tip is still open after **Refresh** (the tab redraws).
4. Each moved text is in its tip, word for word: Allow writes, Navigation, Theme; MQTT's when MQTT is on. The Modbus client has a tip naming the unavailable points and the one-client reason.
5. The browser pass (desktop and phone): every tab draws, no sideways scroll, no console errors, no failed calls.
6. Mutation check: break each part and see a test fail.

## Not covered

1. The MQTT tip in a browser: no test here runs the bridge with MQTT on; the code puts the same line in it. Checked by reading.
2. Screen readers: the (?) is a button with `aria-expanded` and `aria-controls`, the tip `role="tooltip"`; not checked with a reader.
3. Real phones and Safari.

## Results

1. `tests/test_ui_nav.py` (the tips' behaviour, via `check_help`) and `tests/test_ui_actions.py` (each moved text in its tip, word for word; the status line still in view): 15 passed across both files.
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | tips always open | help tips open and close |
   | no hover | help tips open and close |
   | a click while hovering closes it | help tips open and close |
   | closed by a redraw | help tips open and close |
   | a click outside does not close | help tips open and close |
   | Escape does not close | help tips open and close |
   | no phone strip | help tips open and close (outside the screen) |
   | the Theme text changed | each moved explanation is in its tip |

3. Full suite 836 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 159334d against the emulator (2026-12-13): **49/49**.
5. By eye, against the emulator (nothing sent): at 1440 px dark, hovering the Modbus client's (?) shows the tip below it; at 390 px light, a tap shows it as a strip above the bottom bar; no sideways scroll.
6. G1 (the VM) not run: the page only; it runs in the next release's gate.
