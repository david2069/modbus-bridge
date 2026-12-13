# Pause, resume and restart the Modbus client

Part of the [install guide](../../INSTALL.md).

A Modbus device such as the FranklinWH aGate may take only one client. Before another program connects to it, pause the bridge's connection instead of stopping the bridge. This also needs `--settings DIR`, because the pause is saved there and every action is logged.

1. **Pause:** on the device's **Settings** tab, **Pause for 15 min**, **30 min**, **1 h**, or **Pause until** a time, with an optional reason. The page asks first; **Resume now** does not. A dialog then shows each step: sent to the bridge, then waiting for the connection to close (Pause) or for the device to answer (Resume, Restart). It says it worked only when the device's state shows it, and after 60 s says plainly that it was not confirmed, with the device's state at that moment. **Try again** sends it again; **Close** hides the dialog, and the result then shows in the corner of the page. Or `POST /api/v1/devices/{id}/modbus-client/pause` with `{"minutes": 30, "reason": "…"}`, or `{"until": "2026-12-04T21:00:00+11:00", "reason": "…"}`. `{"until": null}` pauses until you resume it.
2. **While paused:**
   - the connection is closed, and nothing is read or written;
   - the points show as unavailable in the API and in Home Assistant, with "paused until … (reason)";
   - writes are refused (503).
   - Devices at the same address and port (units behind one gateway) pause with it, and the answer names them.
3. **Resume:** by itself at the time, within one poll, or with **Resume now** (`…/modbus-client/resume`). The device is checked again before its values are trusted: if another device answers at the address, it is refused.
4. **Restart:** **Restart** (`…/modbus-client/restart`) closes the connection and checks the device again at once. It is refused (409) while paused, so a pause never ends by accident.
5. **The whole bridge:** the same under `/api/v1/modbus-client` acts on every device; `GET /api/v1/modbus-client` says the state of each.
6. **After a restart of the bridge** a pause still holds: the bridge does not connect to that device until the time. Each pause, resume and restart is a row in the control log (the `control_log` table in `modbus-bridge.db` in the settings folder), with the token and reason.
