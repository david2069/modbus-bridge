# Changelog

What changed in the **Modbus Connection Bridge** add-on, newest first. Home Assistant shows
this file as the add-on's **Changelog** link.

The developer changelog, with every change in detail, is
[CHANGELOG.md](https://github.com/david2069/modbus-bridge/blob/main/CHANGELOG.md) in the
repository.

## 0.4.0 — 2026-12-16

### Changed — check your automations
- **The sensor "Grid connection status" is now "aGate status"** (`label.agate_status`), on a
  FranklinWH aGate. It also says when a power dispatch is active or the aGate is restarting.
  The old entity is removed at the first start after the upgrade: **change any automation or
  dashboard that used it.**

### Added
- **Battery Dispatch** on the Dashboard, for a FranklinWH aGate: whether the battery is
  being driven through the Modbus extension registers, through Modbus SunSpec, or both, and
  the command (for example "Force Charge 5000 W, target 80%"). Read only. A new sensor,
  **"Battery dispatch"**, and five raw sensors (disabled by default).
- **Customise the Dashboard:** Settings → This browser → **Customise…** picks which cards and
  top-bar items show, and their order.
- **Top bar:** names the open tab, with **Refresh** and a dark/light switch.
- **Pause, Resume now and Restart** show each step and say they worked only when the device
  shows it. The page asks before it changes **Allow writes**, pauses or restarts.

### Changed
- **Grid** on the Dashboard shows **Connected** or **Disconnected**, now on an aGate too.
- **Settings** is in sub-tabs (Writes, Modbus client, MQTT, Write list, This browser), with
  the explanations behind a small **(?)**. Nothing was removed.

### Fixed
- A failed Pause, Resume or Restart was hidden by the next refresh; it now shows as an error.

## 0.3.0 — 2026-12-12

### Added
- **The sidebar folds to icons:** **Collapse** at its foot (or the logo) leaves a narrow strip;
  hover an icon for its name. Its foot shows the version and links to the docs and to
  **Issues**, where problems with this add-on are reported.

### Changed
- **On a phone** the tabs are in a bar at the bottom of the screen, with **More** for those
  that don't fit. Settings → This browser → **Navigation** keeps the sidebar or the bar.

## 0.2.1 — 2026-12-11

### Added
- **An icon and a logo** in the Add-on Store and on the add-on's page, where Home Assistant
  showed its default, and this **Changelog**. The web page's browser tab shows the same
  green bolt.

## 0.2.0 — 2026-12-10

The first release of the add-on.

### Added
- **The add-on.** Add this repository in the Add-on Store and install **Modbus Connection
  Bridge**. Home Assistant builds it on your machine from the release tag; no image is
  downloaded. Give the device's address in the add-on's Configuration tab.
- **The broker comes from the Supervisor:** with the Mosquitto add-on, nothing to set.
- **The web page in the sidebar,** through Home Assistant's ingress.
- **The Logs tab keeps its lines** across a restart, the newest 50,000.
