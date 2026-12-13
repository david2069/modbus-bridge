# Test plan: the top bar's tab title, device chip and Refresh, and a theme switch (#90)

Step 6, items D and E of the UI alignment.

## Baseline

| | Direct Connect (61af296, 2026-12-13) | Here before | Here after |
|---|---|---|---|
| Tab title in the top bar | on the left (`tabTitle`) | none | on the left, the open tab's name |
| Device / gateway chip | shown even with one gateway | the device list, hidden with fewer than 2 devices | shown whenever there is a device |
| Connection chip | the gateway's link state | Connected / Disconnected (the page's last call to the bridge) | unchanged; the device's own state is in the device chip, e.g. `unit1 (live)` |
| Refresh | button, polls now | none (the page refreshes at the device's interval) | button: fetches now and restarts the interval |
| Theme | Dark / Light toggle, `fwh-theme`, default dark | follows the system only | Dark / Light toggle in the top bar, kept per browser; until one is picked, the system's setting; Settings → This browser → Theme (System / Dark / Light) to go back to the system's |

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_nav.py`: the app in this process (made-up device from `tests/test_api.py`), answered through Playwright routes; no network, no device.
3. The same checks run in the release gates through `tools/browser_pass.py` (`check_topbar`, `check_theme`), so G1s goes from 43 checks to 46 and G1 from 51 to 54.

## Steps and pass/fail

1. **Top bar** at 1440 px: for each of the six tabs, opened from the sidebar, the title reads the tab's name; the device chip is shown with one device and names it; Refresh sends a new `/devices` call at once (well before the device's interval).
2. **Theme** in a browser whose system setting is dark:
   - before any choice: the page is dark (`--bg` is the dark one) and the switch offers Light;
   - the switch: the page turns light, and stays light after a reload;
   - Settings → Theme → System: the page is dark again and the choice is cleared;
   - the same browser with the system set to light, choice Dark: the page is dark.
3. The browser pass (desktop and phone): every tab draws, no sideways scroll at 390 px with the wider top bar, no console errors, no failed calls.
4. Mutation check: break each part and see a test fail.

## Not covered

1. Colour contrast in light mode is the existing light palette (unchanged); not measured.
2. The chart is redrawn on a theme change with the new colours; checked only for no error, not by pixels.
3. Real phones and Safari.

## Results

1. `tests/test_ui_nav.py`: 6 passed (the 4 before, plus the top bar and the theme).
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | no tab title | top bar |
   | device chip hidden with one device (as before) | top bar |
   | Refresh does nothing | top bar |
   | no early theme script (a picked theme lost on reload) | theme |
   | the choice not saved | theme |
   | no dark colours for a picked Dark | theme |
   | Settings → System does not clear the choice | theme |

3. Full suite 827 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 8be2707 against the emulator (2026-12-13): **46/46**, including the three new checks.
5. Looked at by eye, against the emulator: at 1440 px, the title on the left and Refresh and the switch at the right; at 390 px, Refresh and the switch on the title's line, the rest wrapped below, no sideways scroll. The first version wrapped the switch onto a line of its own at 390 px; fixed in 8be2707.
6. G1 (the VM) not run: this changes the page only, not the add-on, packaging or what Home Assistant receives. It runs in the next release's gate.
