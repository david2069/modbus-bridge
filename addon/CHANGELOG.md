# Changelog

What changed in the **Modbus Connection Bridge** add-on, newest first. Home Assistant shows
this file as the add-on's **Changelog** link.

The developer changelog, with every change in detail, is
[CHANGELOG.md](https://github.com/david2069/modbus-bridge/blob/main/CHANGELOG.md) in the
repository.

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
