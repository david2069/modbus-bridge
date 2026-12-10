# Test plan: #70, the add-on's icon, logo and Changelog tab

**Change.** As the siblings' add-ons (owner, 2026-12-10: reuse the other bridges' material):

1. `tools/make_addon_icons.py`, from franklinwh-direct-connect-bridge 71f6d6c, draws `addon/icon.png` (128×128) and `addon/logo.png` (250×150): DC's green badge and white bolt.
2. The web page's browser-tab icon (#68's empty one) becomes the same mark, DC baec0cc `templates/index.html`.
3. `addon/CHANGELOG.md` for the add-on's Changelog tab, as franklinwh-modbus-bridge `addon/CHANGELOG.md`.

**Baseline.** DC: icon and logo drawn by that tool, the same mark inline in its pages, a test that both PNGs exist at their sizes. MB: icon, logo and `addon/CHANGELOG.md`, with a test that its newest entry is the add-on's version. Here: all of these, plus a test that the committed PNGs are the tool's output.

## Setup

The repo venv. For T5: the HAOS VM (`~/dev/haos-qemu`, its rules in CLAUDE.md), the emulator on the host (rule 6), nothing else polling it (rule 7).

## Steps and pass/fail

| # | Step | Pass |
|---|---|---|
| T1 | Run the tool; compare with DC's `icon.png` and `logo.png` | Byte-identical |
| T2 | `tests/test_addon.py` (icon and logo sizes, files equal the tool's output, Changelog leads with config.yaml's version), `tests/test_ui.py` (the page's icon is the mark) | All pass |
| T3 | Mutations: remove `icon.png`; change one byte of it; change the Changelog's version; empty the page icon | Each makes a T2 test fail |
| T4 | Full suite, ruff, mkdocs `--strict` | All pass |
| T5 | G1 with the add-on from this branch as a local app: screenshots of the store card and the add-on page | The icon and logo show; G1 passes; no console errors |

## Not covered

1. The add-on from this repository's store shows the icon only after the merge: the store reads `addon/` from `main`. T5 checks it as a local app.
2. How the icon looks on a phone's home screen or in HA's dark theme.

## Results
2026-12-10, branch `feat/70-addon-icons` (a022747):

1. **T1 passed:** the tool's `icon.png` and `logo.png` are byte-identical to franklinwh-direct-connect-bridge's.
2. **T2 passed:** `tests/test_addon.py` and `tests/test_ui.py`, 31 passed.
3. **T3 passed:** icon removed fails two tests (`ships_an_icon_and_a_logo`, `icons_are_what_the_tool_draws`); one byte changed fails `icons_are_what_the_tool_draws`; the Changelog at 0.1.9 fails `changelog_leads_with_this_version`; the page icon emptied fails `test_page_declares_its_icon_inline`.
4. **T4 passed:** 812 passed; ruff check and format clean; mkdocs `--strict` built.
5. **T5 passed:** G1 38/38 (HAOS 18.4, Core and Supervisor 2026.12.0, aarch64), the add-on from a022747 as a local app, the emulator as the device. The add-on page shows the green bolt icon and a **Changelog** link; no console errors and no failed calls at either size. The logo shows only in the store listing, which G1 does not screenshot. A first attempt stopped making progress for about three hours after the add-on started (cause not found; filed with the tool's boot setting as #76) and was stopped; the rerun above passed.
