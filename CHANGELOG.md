# Changelog

All notable changes to modbus-bridge are listed here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Versions follow [Semantic Versioning](https://semver.org/).

This file starts on 2026-12-06. Nothing has been released yet (version 0.0.1, no tag); for the work before this date, see the git history and the merged pull requests (#2–#9).

## [Unreleased]

### Changed

- The project's name is now **Modbus Connection Bridge** (Modbus ConBridge, MBCB), so it is not confused with FranklinWH Modbus Bridge. The web page title, the docs site and Home Assistant show the new name: the bridge's own HA device is now "Modbus Connection Bridge" (it was "modbus-bridge"). Existing entity ids and history are kept; on a new install the bridge device's two entities get ids from the new name (`sensor.modbus_connection_bridge_bridge_heartbeat`). The repository, the `modbus-bridge` command, Docker names, the MQTT topic prefix and file formats are unchanged.

### Fixed

- Checking or saving a user reading no longer reads the device while its Modbus client is paused, refused or not yet checked after a lost link; it answers 503 with the reason, as the register reader does, and a paused link stays closed (#13).
- A write that the device accepted but whose read-back then failed was reported as "nothing was written". It is now reported as written but not confirmed, with the read-back error, and the control log records the result (#12).
