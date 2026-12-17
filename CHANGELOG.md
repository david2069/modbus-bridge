# Changelog

All notable changes to modbus-bridge are listed here, in the [Keep a Changelog](https://keepachangelog.com/en/1.1.0/) format. Versions follow [Semantic Versioning](https://semver.org/).

This file starts on 2026-12-06; for the work before this date, see the git history and the merged pull requests (#2–#9). Releases are git tags with a GitHub Release; nothing is published to PyPI or as a container image yet.

## [Unreleased]

### Added

- The Home Assistant add-on's log starts with one line naming the bridge's version and the commit it was installed from (`Modbus Connection Bridge 0.4.0, installed from commit …`), so a log shows which code is running (#106).

## [0.4.0] - 2026-12-16

### Added

- **Battery Dispatch** on the Dashboard, for a FranklinWH aGate: says whether the battery is being driven by the Modbus extension registers (17022–17027), by Modbus SunSpec (`704.WSetEna`), by both, or by a dispatch whose source is not known, with each active path's command (for example "Force Charge 5000 W, target 80%"), in Direct Connect's words. Read only. **Home Assistant** gets a new sensor, **"Battery dispatch"** (`label.battery_dispatch`), and five raw sensors for 17022–17027, disabled by default as every raw reading (#110).
- Settings → This browser → **Customise…**: choose which Dashboard cards show and in what order, and which top bar items show (the power dots, SunSpec, the Fetched time, Refresh and the theme switch). The device and the connection status always show. Kept in the browser; **Reset** goes back to everything shown, as before (#103).
- **Pause**, **Resume now** and **Restart** on the web page show a dialog with each step and a seconds counter, and say they worked only when the device's state shows it: paused, or answering again. After 60 seconds the dialog says plainly that it was not confirmed, with the device's state; **Try again** sends it again. Before, a toast said "restarted" even when the device did not answer (#100).
- The web page asks before it changes **Allow writes**, pauses or restarts the Modbus client: **Cancel**, Escape or a click outside does nothing. Each action's result shows in the corner; a success goes after 4 seconds, an error stays until you close it (#96).
- A link can open a tab, or one part of Settings: `/ui#settings/mqtt`, `/ui#logs` (#92).
- The web page's top bar names the open tab, and has **Refresh** (fetch now, instead of waiting for the device's interval) and a switch between dark and light. Until you use the switch, the page follows your device's light or dark setting, as before. Settings → This browser → **Theme** goes back to that (**System**). The choice is kept in the browser (#90).

### Changed

- The Dashboard's **Grid** pill and Live Points' **Grid Status** now show **Connected** or **Disconnected** from SunSpec `701.ConnSt`, so they appear on a FranklinWH aGate too, where they were missing. A device without that point still shows its grid mode from `701.DERMode`, as before (#108).
- **Home Assistant:** the FranklinWH sensor "Grid connection status" is now **"aGate status"** (`label.agate_status`; was `label.grid_connection_status`). Its values also say when a power dispatch is active or the aGate is restarting, so it was not only the grid connection. Its values are unchanged. The old entity is removed from Home Assistant at the bridge's first start after the upgrade; **change any automation or dashboard that used it** to the new entity (#105).
- On the Settings tab, the explanations under Allow writes, MQTT, Navigation and Theme are behind a small **(?)** beside each: hover over it with a mouse, or tap it on a phone. The Modbus client has one too, saying what Pause does. Nothing was removed (#98).
- The Settings tab is in sub-tabs instead of one long page: **Writes**, **Modbus client**, **MQTT**, **Write list** and **This browser**. The browser remembers the one you had open. Nothing in them has changed (#92).
- The device list in the top bar is shown when there is only one device too, so you can see which device the page is showing and its state (#90).

### Fixed

- A failed Pause, Resume or Restart on the web page was hidden by the next refresh almost at once, and the red banner wrongly said the values were not live. Failed actions and exports now show as an error in the corner and leave the values as they are (#95).

## [0.3.0] - 2026-12-12

### Added

- The sidebar can be collapsed to a narrow strip of icons: click **Collapse** at its foot or the logo, and **»** or the logo to open it again. Hovering an icon names it. The choice is kept in the browser. The sidebar's foot now shows the bridge's version and links to GitHub, the docs and Issues (#84).

### Changed

- The web page on a phone (up to 699 px wide, as the sibling bridges) has a tab bar at the bottom instead of a row of buttons at the top. Tabs that don't fit are under **More**, which also links the API docs. It switches when the phone is turned or the window resized. Screens from 700 px wide keep the sidebar; before, it changed at 800 px. Settings → This browser → **Navigation** can force the sidebar or the bottom bar (#82).

## [0.2.1] - 2026-12-11

### Added

- The Home Assistant add-on has an icon and a logo in the Add-on Store and on its page, where it showed Home Assistant's default, and a **Changelog** tab. The icon is franklinwh-direct-connect-bridge's green badge with a white bolt, and the web page's browser tab shows the same mark (#70).

## [0.2.0] - 2026-12-10

### Added

- A **Home Assistant add-on**: add this repository in Home Assistant's Add-on Store and install **Modbus Connection Bridge**. Home Assistant builds it from the release tag; the broker comes from the Supervisor; the web page opens in the sidebar. See INSTALL.md, "3. Home Assistant add-on" (#60).
- Every option of `modbus-bridge run` can also be set by an environment variable, named as the siblings name theirs: the option in capitals, with `_` for `-` (`--device-host` is `DEVICE_HOST`). A flag wins over its variable; a bad value stops the start, naming the variable. See INSTALL.md, "Settings from environment variables".
- With `--settings`, the Logs tab's lines are also kept in `modbus-bridge.db`, the newest 50,000, as both sibling bridges keep theirs: they survive a restart, the tab shows the lines from before it, and **Export** covers them all. Without `--settings`, nothing changes (#56).

### Changed

- The web page's links and API calls are relative to the page, so it works under Home Assistant's ingress path; the bare address now redirects to `ui` instead of `/ui` (#60).

### Fixed

- The web page no longer logs a "404 /favicon.ico" error in the browser console on every load: it declares an (empty) icon of its own (#68).

## [0.1.0] - 2026-12-10

The first release.

### Added

- **Last Command** and **Last Command Result** in Home Assistant for each device with a control log (`--settings`), as the Direct Connect bridge has: the last write sent, and whether it was sent, accepted, confirmed, refused or failed, with the reason. Shown again after a restart (#51).
- **Logs → Writes → Export CSV / Export JSON**, and `GET /api/v1/devices/<id>/control-log/export` with `since`, `until` and `limit`: the control log as a file, with serials and IP addresses masked, as FranklinWH Modbus Bridge's `/modbus-writes` (#51).
- The control log now records, for each write, what was actually sent (the register address and the raw register values) and the device's reply (`ok`, or the error with its Modbus exception code), as FranklinWH Modbus Bridge's write audit does. Each row is saved before the request is sent; if it cannot be saved, nothing is sent. Rows are kept for 90 days, at most 200,000 (#51).

- `GET /api/v1/health` also returns the bridge's `version`, as both sibling bridges' health checks do. Every pull request now installs the bridge by each route in INSTALL.md (Docker Compose, Docker, pip; with and without a broker) against the FranklinWH gateway emulator and checks that it starts, polls and publishes to MQTT (#48).

### Changed

- The control log moved from `control-<id>.jsonl` to `modbus-bridge.db` (SQLite) in the `--settings` folder. Existing files are copied in once on first start and left as they are; Logs → Writes and `GET /api/v1/devices/<id>/control-log` show the same entries, with times to the millisecond (#51).

- The project's name is now **Modbus Connection Bridge** (Modbus ConBridge, MBCB), so it is not confused with FranklinWH Modbus Bridge. The web page title, the docs site and Home Assistant show the new name: the bridge's own HA device is now "Modbus Connection Bridge" (it was "modbus-bridge"). Existing entity ids and history are kept; on a new install the bridge device's two entities get ids from the new name (`sensor.modbus_connection_bridge_bridge_heartbeat`). The repository, the `modbus-bridge` command, Docker names, the MQTT topic prefix and file formats are unchanged.

### Fixed

- Two bridges on one MQTT broker knocked each other off in a loop, because the bridge's own Home Assistant device connected as `modbus_bridge_bridge` on every install. It now connects with an id unique to the install (`<prefix>_bridge_` and 8 random characters), kept in the `--settings` folder as `mqtt-client-id`, as FranklinWH Modbus Bridge does (its #118). Topics and entity ids are unchanged (#17).
- The bridge's Home Assistant heartbeat stopped for good, while the bridge kept running, after one API answer that was not the device list (for example a proxy's HTML error page). Such an answer now skips that heartbeat with a warning, and heartbeats resume on the next good answer (#18).
- **Logs → Export** could leave a device's serial readable: in lower case, as it appears in MQTT topics and unique ids, and the serial of another device that answered at a device's address. These are now masked too, ignoring case (#16).
- After a reconnect that found a changed model chain, one failed read could leave the bridge reading the old chain until restart. Nothing is changed now until the new chain is read; until then the points are unavailable and the check is tried again (#14).
- A poll that failed with an unexpected error (for example a rule that overflows) left the last values published as current. All points are now unavailable with the reason, and the error is logged once (#15).
- Checking or saving a user reading no longer reads the device while its Modbus client is paused, refused or not yet checked after a lost link; it answers 503 with the reason, as the register reader does, and a paused link stays closed (#13).
- A write that the device accepted but whose read-back then failed was reported as "nothing was written". It is now reported as written but not confirmed, with the read-back error, and the control log records the result (#12).

[Unreleased]: https://github.com/david2069/modbus-bridge/compare/v0.4.0...HEAD
[0.4.0]: https://github.com/david2069/modbus-bridge/compare/v0.3.0...v0.4.0
[0.3.0]: https://github.com/david2069/modbus-bridge/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/david2069/modbus-bridge/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/david2069/modbus-bridge/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/david2069/modbus-bridge/releases/tag/v0.1.0
