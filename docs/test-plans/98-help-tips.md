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
