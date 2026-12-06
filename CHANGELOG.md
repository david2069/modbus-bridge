# Changelog

All notable changes to modbus-bridge are listed here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Versions follow [Semantic Versioning](https://semver.org/).

This file starts on 2026-12-06. Nothing has been released yet (version 0.0.1, no tag); for the work before this date, see the git history and the merged pull requests (#2–#9).

## [Unreleased]

### Fixed

- After a reconnect that found a changed model chain, one failed read could leave the bridge reading the old chain until restart. Nothing is changed now until the new chain is read; until then the points are unavailable and the check is tried again (#14).
- A poll that failed with an unexpected error (for example a rule that overflows) left the last values published as current. All points are now unavailable with the reason, and the error is logged once (#15).
- Checking or saving a user reading no longer reads the device while its Modbus client is paused, refused or not yet checked after a lost link; it answers 503 with the reason, as the register reader does, and a paused link stays closed (#13).
- A write that the device accepted but whose read-back then failed was reported as "nothing was written". It is now reported as written but not confirmed, with the read-back error, and the control log records the result (#12).
