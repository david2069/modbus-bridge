## What changed

<!-- One or two sentences. -->

## Issue and labels

<!-- "Refs #N", never Fixes/Closes: the issue is closed only after the change is checked in a release.
     Labels (CLAUDE.md "Issues, severity and labels"): a type (bug | enhancement | documentation | chore),
     a severity (sev:S1-blocker … sev:S4-low) and an area (area:...). -->

Refs #

Regression risk: <!-- low | medium | high — and what it touches -->

## Evidence

<!-- CLAUDE.md "Evidence": cite the source for every claim about what a point means or how a
     device behaves (public document with revision and date, a live read with time and firmware,
     or the code). Say what is unverified. -->

## Test plan

<!-- docs/test-plans/<step>.md, written before the tests, with the results filled in. -->

## Mutation check

<!-- Required for code changes. "A test that passes with the fix disabled proves nothing."
     Disable the change, run the tests, and paste which ones failed. -->

Disabled the change; these tests failed:

## Verification

<!-- Paste the counts, and say what was NOT run. -->

- [ ] `pytest -q`: N passed
- [ ] `ruff check .` and `ruff format --check .`: clean
- [ ] `mkdocs build --strict`: clean
- [ ] Emulator run (say which emulator, its commit and profile, and what it does not model)
- [ ] Real device, arranged by the owner (say which clients were active)

## Changelog

- [ ] `CHANGELOG.md` updated under `[Unreleased]`, or this change is not user-facing

## Publishable

- [ ] No serials, MACs, LAN IPs, home-directory paths, names or emails (masked, or `192.0.2.x`)
