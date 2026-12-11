# Test plan: the sidebar's icon rail and footer (#84)

Step 6, items B and C of the UI alignment.

## Baseline

| | Direct Connect (sidebar.html b751689, app.js 4843cf2) | FranklinWH Modbus Bridge (sidebar.html 256d8e0) | Here before | Here after |
|---|---|---|---|---|
| Collapse | 56 px icon rail; logo, Collapse and Expand switch it | Collapse ◀ / ▶ | fixed 220 px | as Direct Connect |
| Names when collapsed | tip beside the rail on hover, hides after 1.5 s | the same | — | the same, and on keyboard focus |
| Kept | in the browser, saved only from 700 px wide; a phone starts collapsed | not kept | — | as Direct Connect |
| Footer | version | GitHub · Docs · Issues · Discussions, "Unofficial …", version | "Unofficial …", API /docs | GitHub · Docs · Issues, "Unofficial …", API /docs, version (no Discussions: not enabled on this repo) |

## Setup

`tests/test_ui_nav.py` (real Chrome, the app in this process, Security on, made-up device), and the same check in `tools/browser_pass.py` for the release gates.

## Steps and pass/fail

1. Footer: the version equals `/api/v1/health`'s; links GitHub, Docs, Issues, each in a new window.
2. Collapse: the sidebar goes from over 200 px to 60 px or less, and no label shows.
3. Hovering Logs on the rail shows a tip reading "Logs".
4. After a reload it is still collapsed; Expand brings it back over 200 px.
5. The #82 checks (bottom bar, every tab on a phone) still pass.
6. Mutation check.

## Not covered

1. Touch screens wider than 699 px (a tablet): no hover, so no tip; the labels are back when expanded.
2. The version line when health fails reads "version not known": written, not tested.
3. Safari and Firefox.

## Results (2026-12-11)

1. `tests/test_ui_nav.py`: 4 passed.
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | rail not narrowed | sidebar test |
   | labels shown in the rail | sidebar test |
   | no tip | sidebar test |
   | rail not kept | sidebar test |
   | wrong version shown | sidebar test |
   | footer links missing | all four (the page script stops) |

3. `tests/test_ui.py::test_page_loads_nothing_from_outside` forbade every outside `href`, links included. It now allows exactly the three footer links (in `<a>`, new window) and still fails on anything else: with `chart.js` pointed at an outside address it fails.
4. Full suite, ruff, mkdocs and G1s: in the pull request.
