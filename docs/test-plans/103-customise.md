# Test plan: Customise the Dashboard cards and the top bar (#103)

Step 6, item I of the UI alignment. Approved by the owner on 2026-12-14.

## Baseline

| | Direct Connect (aa3c0c4, 2026-12-14) | Here before | Here after |
|---|---|---|---|
| Where | a Customise dialog: top bar, sidebar, cards | none | Settings → This browser → **Customise…**: a dialog with Dashboard cards and Top bar |
| Dashboard cards | show or hide, move (`toggleDashCard`, `moveDashCard`) | fixed order, all shown | show or hide, move up or down: the 7 cards and Power History |
| Top bar | show or hide its items; gateway and connection locked | all shown | show or hide the power dots, SunSpec, Fetched time, Refresh and the theme switch; the device and the connection status always shown (greyed, ticked) |
| Sidebar | show or hide tabs | — | not in this item: no tab can disappear |
| Kept | per browser (`fwh-local-dash-cards`, `fwh-local-dash-order`, `fwh-local-topbar`) | — | per browser (`modbus-bridge-dash`, `modbus-bridge-topbar`); **Reset** clears both |
| Default | all shown | — | all shown, in today's order: nothing changes for anyone who does not use it |

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_nav.py`: the app in this process (made-up device from `tests/test_api.py`), answered through Playwright routes; no network, no device.
3. The same check runs in the release gates through `tools/browser_pass.py` (`check_customise`), so G1s goes from 49 checks to 50 and G1 from 57 to 58. It changes only the browser's own storage, in a context of its own; it sends nothing to the bridge.

## Steps and pass/fail

1. Settings → This browser → **Customise…** opens the dialog; it lists the 8 cards in today's order and the top bar's 5 items, all ticked; Device and Connection status are ticked and cannot be changed.
2. Untick Battery: the Dashboard no longer shows it. Move Power History up once: it is now before Live Points. Untick Refresh and SunSpec: the top bar no longer shows them; the device and the connection status still show.
3. Reload: all of 2 is kept.
4. **Reset**: every card and item shows again, in today's order, and the browser keeps nothing for it.
5. The first card's Up and the last card's Down are disabled.
6. Every card hidden: the Dashboard says so and how to show them again, not an empty page.
7. Escape and a click outside close the dialog.
8. The browser pass (desktop and phone): every tab draws, no sideways scroll, no console errors, no failed calls.
9. Mutation check: break each part and see a test fail.

## Not covered

1. A card the device has no points for is not drawn whatever the choice (as before); the list still offers it.
2. Dragging to reorder (Direct Connect has Up and Down too); not here.
3. Real phones and Safari.

## Results

1. `tests/test_ui_nav.py`: 9 passed (the 8 before, plus Customise).
2. Mutation check, each alone, the page restored after; each failed the Customise check:

   | Broken |
   |---|
   | a hidden card still drawn |
   | the order not applied |
   | the choice not kept |
   | the top bar choice not applied |
   | Reset keeps the choice |
   | the device and connection status can be unticked |
   | no message when every card is hidden |
   | the first Up not disabled |

3. Full suite 839 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 363a553 against the emulator (2026-12-14): **50/50**, including the new check.
5. Looked at by eye against the emulator, at 1440 px and 390 px: the dialog fits (a shorter screen than 844 px, where it should scroll inside, was not tried), Battery hidden and Power History before Live Points on the Dashboard, SunSpec gone from the top bar, no sideways scroll. The first Up and last Down were disabled but looked the same as the others; they are now faded.
6. G1 (the VM) not run: the page only; it runs in the next release's gate.
