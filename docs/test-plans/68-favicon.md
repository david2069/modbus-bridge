# Test plan: #68, the web page asks for /favicon.ico and gets 404

**Change.** `ui/index.html` declares its icon inline (`<link rel="icon" href="data:,">`), so
the browser never asks the bridge for `/favicon.ico`. As franklinwh-direct-connect-bridge
854cc7b `templates/index.html` (an inline `data:` icon "silences the browser's
/favicon.ico 404"). The icon is empty: its design is the owner's, with the add-on icon (#70).

## Setup

The repo venv; for T3, Playwright and Google Chrome, and franklinwh-gateway-emulator on its
own port (rule 6), with nothing else polling it (rule 7).

## Steps and pass/fail

| # | Step | Pass |
|---|---|---|
| T1 | `tests/test_ui.py::test_page_declares_its_icon_inline` | The page has one `rel="icon"` link, a `data:` URL |
| T2 | Mutation: remove the link, run T1 | T1 fails |
| T3 | Bridge on the emulator, `tools/browser_pass.py` | No console errors, no failed HTTP calls, every tab check passes |
| T4 | Full suite, ruff, mkdocs `--strict` | All pass |

## Not covered

1. The icon's look: none is drawn until #70 gives one.
2. G1 on the HAOS VM: the page is the same file there; G1 runs at the release.

## Results
2026-12-10, branch `fix/68-favicon`:

1. **T1 passed:** the new test passes; `tests/test_ui.py` 11 passed.
2. **T2 passed:** with the link removed, `test_page_declares_its_icon_inline` fails (1 failed, 10 passed).
3. **T3 passed:** the bridge from this branch on the emulator, nothing else polling it: 26/26
   browser checks, `browser-console.log` and `http-failures.log` empty. Before the change it
   was 25/26, the one failure being this 404 (#67's run).
4. **T4 passed:** 809 passed; ruff check and format clean; mkdocs `--strict` built.
