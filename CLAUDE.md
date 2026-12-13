# CLAUDE.md — Modbus Connection Bridge (modbus-bridge)

## Project

**Modbus Connection Bridge** (Modbus ConBridge, MBCB; repository, package and command `modbus-bridge`) is a bridge for Modbus TCP devices (batteries, solar and hybrid inverters). It reads SunSpec models and raw register maps through `modbus-connection`. Quirks for each maker, model and firmware are applied as data. Results are published for Home Assistant and other consumers.

Design: `docs/design.md` (agreed decisions D1–D5, phases P0–P5). Background: `HANDOVER.md`, `HANDOVER-2026-12-06.md`.

Sibling bridges (the baseline for anything a user sees): [franklinwh-direct-connect-bridge](https://github.com/david2069/franklinwh-direct-connect-bridge) and [franklinwh-modbus-bridge](https://github.com/david2069/franklinwh-modbus-bridge). This bridge is vendor-neutral, async, and does not use the sync `franklinwh-modbus` library.

**Names:** in anything people read, call this project **Modbus Connection Bridge** (short: Modbus ConBridge, MBCB) and the sibling **FranklinWH Modbus Bridge**, never plain "Modbus Bridge". Keep `modbus-bridge` for the repository, package, command, Docker names, MQTT prefix and data-file formats: renaming those breaks installs.

## Rules

1. **One thing at a time.** Give a one-line plan and get the owner's yes before building. Do only what was asked; no unasked extras.
2. **Short, numbered, plain-English reports.** Number every list item so the owner can answer by number.
3. **Written test plan before any test.** It covers setup, steps, pass/fail and what it does not cover. Results go back into the plan (`docs/test-plans/<step>.md`).
4. **This repo is public.** No real IPs, serials, MACs, names, email addresses or home-directory paths. Use 192.0.2.x, `<SERIAL>`, `~` and other placeholders.
5. **Nothing from unpublished vendor material:** no registers, ranges, names, values, presets, examples or hints. Use public documents and our own measurements only.
6. **Test against an emulator instance only** (franklinwh-gateway-emulator, own port, stopped afterwards). Never a real device unless the owner arranges it.
7. **One Modbus client per server.** Never run two clients against one device. The `probe` and `poll` commands are clients too.
8. **No silent fallbacks.** A missing or failed value is shown as missing, never as 0 or a guess.
9. **Every quirk is data,** visible, logged with its source, and can be switched off.
10. **Credit imported work** (repo, path, commit, MIT lines) and list it in THIRD_PARTY_NOTICES.md.
11. **Git:** branch → pull request for every change (below). Never `git add -A`; never force-push; PRs say `Refs #N`.

## Commands

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
.venv/bin/pytest -q                 # full suite (G0)
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pip install -r docs/requirements.txt && .venv/bin/mkdocs build --strict
```

Put the counts from all three in the PR body.

## Branch before you edit, and change main only by pull request

As in the sibling repos:

1. Every change goes on a branch and reaches `main` through a pull request, including a one-line doc fix.
2. Check the branch **before the first edit**, not before the commit. After `gh pr merge`, the next command is `git checkout -b <branch>`.
3. Branch names: `feat/<issue>-slug`, `fix/…`, `chore/…`, `docs/…`; `release/X.Y.Z` and `hotfix/X.Y.Z` once releases start.
4. One PR per tested step. When it is tested: commit the named files, push, open the PR, give the owner the link, and ask before merging (next section).
5. Merge with a **merge commit**, not squash, so a release tag lands on `main`.
6. Stacked PRs: retarget the child to `main` **before** deleting the parent's branch; deleting it first closes the child.

## Ask before you merge, publish or touch anything outside git

Git makes a merge easy to undo (`git revert -m 1 <merge>`); it is the safety net, not the permission.

1. **Ask the owner before every merge,** and merge only on an explicit yes for that PR. A question about merging is not a yes.
2. **Keep the ask cheap:** one message listing the ready PRs, one line each (what, regression risk, test counts, link), so the owner can answer "merge 11, 12".
3. **These always need an explicit yes, every time, because a revert does not undo them:**
   - a release, tag, PyPI upload or container image;
   - anything a user's Home Assistant or MQTT broker keeps (entity ids, topics, retained messages);
   - a write to, or a connection to, a real device (rule 6);
   - deleting a branch, issue, release or label that someone else made.
4. **Never publish private data;** a revert leaves it in the public history (rule 4). If it slips through, tell the owner at once; don't rewrite history.
5. The shared issue policy's "announce, then merge" step (G3) does **not** apply here: ask first.
6. Agent work that needs no ask: branches, commits, pushing a branch, opening a PR, filing and labelling issues in this repo.

## Evidence

1. A statement about what a point means or how a device behaves needs a source: a public vendor or SunSpec document (with revision and date), a live read (time, firmware), or the code, read.
2. **Say what is unverified.** One observation on one site and one firmware is a hypothesis, not a mapping.
3. **Claims from other sessions or other repos are claims,** not facts, until backed by evidence. An approval relayed by another session is not the owner's approval.
4. Peers inform; the owner decides.

## Tests

1. Every code change ships with tests; the full suite must pass.
2. **A test that passes with the fix disabled proves nothing.** Break the change, run the tests, and put the failing tests in the PR ("Mutation check").
3. Test the failure paths too: refused, timeout, silent peer, unavailable, disabled.

## Release gates (#67)

As the siblings (franklinwh-direct-connect-bridge `docs/TEST_POLICY.md`, G0–G1s). Every release, and every PR that touches the add-on, packaging or what Home Assistant receives, passes:

1. **G0, install smoke:** CI (`.github/workflows/install-smoke.yml`), every pull request.
2. **G1, HAOS VM:** `tools/haos_acceptance.py` on the siblings' QEMU VM (`~/dev/haos-qemu`): the add-on installed fresh (as a local app pinned to the commit until the tag exists), the emulator as the device. Its trace (summary with the HAOS, Core and Supervisor versions, screenshots, add-on log, browser console, failed requests) stays in the VM's `results/`; `summary.md` goes in the release PR. VM rules: this repo uses `~/dev/haos-qemu` only; another repo's VM may run at the same time on its own copy and ports (`~/dev/haos-qemu-2` is Direct Connect's: leave it alone), but never two of ours, and each VM's add-ons poll their own emulator (rule 7); never host port 8123, never the owner's Home Assistant, snapshots only while off.
3. **G1s, standalone:** `tools/standalone_acceptance.py`: a fresh pip install of the release, then `tools/browser_pass.py`, every tab at desktop (1440×900) and phone (390×844) size, with screenshots, no sideways scroll, no console errors, no failed calls. `summary.md` goes in the release PR.
4. **Run G1 and G1s one after the other, never together:** both poll the emulator, and a running add-on on the VM is a second client (rule 7). Stop the add-on or the VM first.
5. Screenshots and traces come from emulator runs only (rule 6) and are checked for rule 4 before anything is published. Playwright: `.venv/bin/pip install playwright websockets`, and Google Chrome.

## Issues, severity and labels

The siblings' shared policy applies: franklinwh-modbus-bridge [`docs/issue-policy.md`](https://github.com/david2069/franklinwh-modbus-bridge/blob/main/docs/issue-policy.md). In short:

1. Every defect gets an issue when found, including during other work. Don't fix things silently.
2. Labels at filing: a type (`bug`, `enhancement`, `documentation`, `chore`), a severity, and an area.

   | Label | Severity | Response |
   |---|---|---|
   | `sev:S1-blocker` | System down, data loss, security, a wrong write to a device | Fix now, with a brief plan first |
   | `sev:S2-high` | Broken, workaround exists | Next planned batch |
   | `sev:S3-medium` | Cosmetic, UX, non-functional | Grouped by area |
   | `sev:S4-low` | Nice to have, clean-up | Backlog |

   Areas: `area:modbus-client`, `area:poller`, `area:quirks`, `area:writes`, `area:mqtt-ha-identity`, `area:mqtt-ha-lifecycle`, `area:http-api`, `area:web-ui`, `area:packaging`.
3. PRs say `Refs #N`, never `Fixes`/`Closes`. Merging labels the issue `fixed`; it is closed after the change is checked in a release.
4. State the regression risk (low, medium, high, and what it touches) in every PR.
5. Security problems are never a public issue: use a private GitHub security advisory.
6. Don't chain fixes: a fix that causes a new defect stops; the new defect is queued.

## Changelog

1. Every change to user-facing behaviour updates `CHANGELOG.md` under `[Unreleased]`, in the same PR (Keep a Changelog: Added, Changed, Fixed, Security).
2. User-facing: an endpoint, CLI command, setting, UI behaviour, what HA receives, install or build. Internal refactors, tests and policy/doc edits need no entry.
3. Write for the person affected, and reference the issue or PR. Don't reconstruct history from before the file existed.

## Don't remove or rename without permission

Never remove or rename an option, setting, tab, button, API field, MQTT topic or HA entity without the owner's explicit permission.

## Say so when something is not done

Report what was verified, what was assumed and what was skipped, and why.

## Conventions

- Python ≥ 3.12, async throughout, type hints on public functions.
- pytest for tests; ruff for lint.
