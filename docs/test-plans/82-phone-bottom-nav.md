# Test plan: phones get a bottom tab bar (#82)

Step 6, item A of the UI alignment.

## Baseline

| | Direct Connect (4843cf2, 2026-12-11) | FranklinWH Modbus Bridge (4049fa9, 2026-12-07) | Here before | Here after |
|---|---|---|---|---|
| Phone cut-off | `matchMedia('(max-width: 699px)')` | the same (`PHONE_NAV_QUERY`) | CSS at 800 px | 699 px, `matchMedia` |
| Phone navigation | bottom bar, More sheet | bottom bar, More sheet | sidebar wrapped into rows at the top | bottom bar, More sheet (Direct Connect's, the newer) |
| Bar slots | `max(4, floor(width / 64))` | | | the same |
| Layout choice | Settings: Auto / Sidebar only / Bottom bar only, per browser | none | none | as Direct Connect |
| Docs link on a phone | in the More sheet | | hidden | API docs in the More sheet |

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_nav.py`: the app in this process (made-up device from `tests/test_api.py`), Security on, answered through Playwright routes; no network, no device.
3. The same checks run in the release gates through `tools/browser_pass.py` (G1s against the emulator).

## Steps and pass/fail

1. At 360, 699, 700 and 800 px: 699 px and less show the bottom bar and hide the sidebar; 700 and 800 px the reverse. Pass: each as stated, and no sideways scroll.
2. At 360 px (5 slots for 6 tabs): More is shown; picking Settings in the sheet opens it, closes the sheet and marks More as holding the open tab. At 390 px (6 slots) all six tabs are on the bar and there is no More.
3. Every tab opens at 390 and 360 px, by the bar or through More, with no page errors.
4. At 800 px: Settings → Navigation → Bottom bar only shows the bar, is still in force after a reload, and Auto brings the sidebar back.
5. Desktop and phone (1440 and 390 px) in the browser pass: every tab draws, no sideways scroll, no console errors, no failed calls.
6. Mutation check: break each part and see the tests fail.

## Not covered

1. Real phones and Safari: Chrome's phone emulation only (touch, 390 × 844).
2. The iPhone home-bar inset (`env(safe-area-inset-bottom)`) is in the CSS but not measured.
3. Turning a real phone; the switch on resize is checked by the width at load and the `matchMedia` change, not by rotating.
4. CI has no Chrome: `tests/test_ui_nav.py` is skipped there, and runs locally and in the gates.

## Results (2026-12-11)

1. `tests/test_ui_nav.py`: 3 passed (steps 1–4).
2. Mutation check, each run alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | cut-off moved to 800 px | layout test |
   | no More (every tab on the bar) | layout test; every tab at 360 px |
   | Navigation choice not kept | layout test |
   | sheet stays open after a pick | layout test; every tab at 360 px |
   | sidebar not hidden on a phone | layout test |

3. Full suite, ruff, mkdocs: in the pull request.
4. Step 5 (G1s on this branch against the emulator): in the pull request.
