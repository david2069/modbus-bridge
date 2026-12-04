# Test plan: a github.io docs site

Status: written on 2026-12-05, before the change; run the same day. All passed. Item 6 (the README link to the site) was missed in the first commit and added after T8.

## 1. Purpose

The owner asked whether there is a github.io version of the docs (owner, 2026-12-04). There is not. The three sibling repos each have one, built with MkDocs Material by a GitHub workflow:
- https://david2069.github.io/franklinwh-direct-connect-bridge/
- https://david2069.github.io/franklinwh-modbus-bridge/
- https://david2069.github.io/franklinwh-modbus/

This adds the same for modbus-bridge, at https://david2069.github.io/modbus-bridge/.

1. **One source for each page.** The site has no copies that can drift from the files.
   - **Home** is `README.md` and **Install** is `INSTALL.md`, both brought in with `mkdocs-include-markdown-plugin`.
   - **Guide** is the pages in `docs/guide/`: the web page, Home Assistant, the API, writes and pause. They moved there from `INSTALL.md`; see `install-restructure.md`.
   - **Design** is `docs/design.md`, as it is.
   - The plugin rewrites the relative links and pictures, so the screenshots in `docs/images/install/` show on the site.
   - A small MkDocs hook turns links to `README.md` and `INSTALL.md` into links to the site's Home and Install pages, so the same files work on GitHub and on the site.
2. **What is not published:**
   - `docs/test-plans/` and `docs/research/` are working notes;
   - `HANDOVER.md` and `CLAUDE.md`.
   - They stay in the repo, as in the siblings, whose sites leave out design notes.
3. **`mkdocs.yml`:** in the same style as Modbus Bridge's: Material theme with dark and light, search, copy buttons for code, and links to the repo and its issues.
4. **`.github/workflows/docs.yml`:** a copy of Modbus Bridge's.
   - It runs on a push to `main` that changes the docs, `README.md`, `INSTALL.md` or `mkdocs.yml`, or on request.
   - It runs `mkdocs build --strict`, so a broken link stops the build.
   - It deploys with `actions/deploy-pages`.
5. **Turning Pages on:** the repo's Pages source is set to "GitHub Actions" (`gh api`, a repo setting).
   - **This is outward-facing, so it is done only on the owner's yes,** after the files are committed and pushed.
   - Until then, nothing is published.
6. **README:** the "Install guide" line also links to the site.
7. **Tool versions:** `mkdocs`, `mkdocs-material` and `mkdocs-include-markdown-plugin` are pinned in `docs/requirements.txt`, and the workflow installs from it. They are not added to the bridge's own dependencies.

## 2. Setup

1. A scratch virtual environment, Python 3.12, with `docs/requirements.txt`.
2. `mkdocs serve` on 127.0.0.1:8124, and headless Chrome on 9333. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `mkdocs build --strict` | Builds with no warning | Any warning or error |
| T2 | The built `site/` | Has Home, Install, the five Guide pages and Design; no page from `docs/test-plans/`, `docs/research/`, `HANDOVER.md` or `CLAUDE.md` | A working note is published, or a page is missing |
| T3 | `mkdocs serve`; open Home, Install, the Guide pages and Design in headless Chrome, and take screenshots | The text matches the files; the three web-page screenshots show; the links between pages work (Home → Install, Install → Guide, Guide → Install) | A picture or link is broken |
| T4 | Search the site for "pause" | Finds the Pause guide page | Nothing found |
| T5 | Rule 4: search `site/` for IP addresses, emails and serials | Only 192.0.2.x, 127.0.0.1, the emulator's mock serials and placeholders | Anything else |
| T6 | The workflow file: `actionlint` if available, otherwise read against Modbus Bridge's | Valid; the same actions and permissions | Not valid |
| T7 | `.venv/bin/pytest`, `ruff check .`, `ruff format --check .` | Unchanged: all pass | Any fails |
| T8 | After the owner's yes: commit and push, turn on Pages, and watch the workflow run | The run passes; https://david2069.github.io/modbus-bridge/ answers 200 with the Home page | The run fails, or the page is not served |
| T9 | Stop `mkdocs serve` and Chrome | Ports 8124 and 9333 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. API reference pages, such as an OpenAPI page. Today the API is in `INSTALL.md` section 8, and that page is published.
2. A custom domain.
3. Splitting the two install routes into pages of their own, as Modbus Bridge does. Each is one section of `INSTALL.md` for now.

## 5. Results

Run on 2026-12-05 on macOS, Python 3.12.15, with mkdocs 1.6.1, mkdocs-material 9.8.2 and mkdocs-include-markdown-plugin 7.3.2 (pinned in `docs/requirements.txt`); headless Chrome for T3 and T4.

**Seen, not changed:** mkdocs-material prints that it reaches end of life on 2027-05-05, with Zensical as its successor. The siblings use the same tool; moving can be a later step.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `mkdocs build --strict`: built in 0.16 s, no warning. |
| T2 | Pass | Pages: Home, Install, the five Guide pages and Design (and 404). The three screenshots are copied. Nothing from `docs/test-plans/` or `docs/research/`, and no `HANDOVER.md` or `CLAUDE.md`. |
| T3 | Pass | Each page shows its title and text; the three web-page screenshots load. Links: Home → `install/#try-it-without-a-device`; Install → `guide/writes/`; Guide → `install/`. A script found every link and anchor in the 8 pages (0 broken). Links to `LICENSE` go to the file on GitHub. |
| T4 | Pass | A search for "pause" lists "Pause, resume and restart the Modbus client" first, then Install and Home. |
| T5 | Pass | In the site's text: 127.0.0.1, 192.0.2.10, 192.0.2.11 and 192.0.2.20 only; no email or serial. |
| T6 | Pass | No `actionlint` here. The workflow parses as YAML, with jobs `build` and `deploy` and the permissions `contents: read`, `pages: write` and `id-token: write`. It is the same as Modbus Bridge's except that it installs from `docs/requirements.txt` and also runs on changes to `README.md`, `INSTALL.md` and the hook. |
| T7 | Pass | `645 passed`; `All checks passed!`, 120 files already formatted. |
| T8 | Pass | Owner's yes. Pushed as 175ec4e; Pages turned on with GitHub Actions as the source. Run 47342664677 (started by the push): build and deploy both `success`. https://david2069.github.io/modbus-bridge/ answers 200 with the title "modbus-bridge"; `/install/`, `/guide/pause/`, `/guide/web-page/`, `/design/` and a screenshot answer 200; a test-plan path answers 404. |
| T9 | Pass | `mkdocs serve` and Chrome stopped; ports 8124 and 9333 free; `site/` removed (and now in `.gitignore`). The owner's 5120 and 8080 untouched. |
