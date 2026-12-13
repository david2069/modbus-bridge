# Test plan: Settings in sub-tabs, each with its own link (#92)

Step 6, item F of the UI alignment.

## Baseline

| | Direct Connect (61af296, 2026-12-13) | Here before | Here after |
|---|---|---|---|
| Settings layout | sub-tabs (`settingsSub`) | one long page | sub-tabs: Writes, Modbus client, MQTT, Write list, This browser |
| Sub-tab kept | per browser (`fwh-settings-sub`) | — | per browser (`modbus-bridge-settings-section`), as the Logs tab |
| Link to one | `#tab/view`, read once then cleared (`openFromHash`) | none | `#settings/<section>` and `#<tab>`, read once then cleared |

## Setup

1. `.venv` with Playwright and Google Chrome.
2. `tests/test_ui_nav.py`: the app in this process (made-up device from `tests/test_api.py`), answered through Playwright routes; no network, no device.
3. The same check runs in the release gates through `tools/browser_pass.py` (`check_settings`), so G1s goes from 46 checks to 47 and G1 from 54 to 55. The Navigation and Theme checks now open **This browser** first.

## Steps and pass/fail

1. Settings shows five sub-tabs in this order: Writes, Modbus client, MQTT, Write list, This browser.
2. Each sub-tab shows its own part and not the others: Writes has the Allow writes box; Modbus client its heading; MQTT its heading; Write list "Points that may be written"; This browser the Navigation and Theme choices.
3. The open sub-tab is still open after a reload (back on Settings).
4. Opening `/ui#settings/mqtt` shows Settings with MQTT open, and the address no longer has the fragment.
5. Opening `/ui#logs` shows the Logs tab. An unknown fragment (`#nope/x`) leaves the page on Dashboard.
6. The browser pass (desktop and phone): every tab draws, no sideways scroll, no console errors, no failed calls.
7. Mutation check: break each part and see a test fail.

## Not covered

1. The sidebar does not list the sub-tabs (Direct Connect's `navChildren`); not in this item.
2. Real phones and Safari.
3. This browser while the bridge's settings are still loading: the code draws it without them (it needs nothing from the bridge), but no test holds the settings back to show it.

## Results

1. `tests/test_ui_nav.py`: 7 passed (the 6 before, plus Settings).
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | sub-tab not kept | Settings |
   | MQTT sub-tab shows Writes | Settings |
   | Writes shows everything (as before) | Settings |
   | no link on load | Settings |
   | no link in an open page | Settings |
   | fragment not cleared | Settings |

3. Full suite 828 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 70cb5c0 against the emulator (2026-12-13): **47/47**.
5. G1 (the VM) not run: the page only; it runs in the next release's gate. A link through Home Assistant's ingress (the page in Home Assistant's frame) is not checked here.
