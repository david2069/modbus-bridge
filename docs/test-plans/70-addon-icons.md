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
