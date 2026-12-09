# The web page

Part of the [install guide](../../INSTALL.md).

Open <http://127.0.0.1:8080/> (or `/ui`). With Security on ([Security](../../INSTALL.md#security)), paste the token when the page asks.

It opens on the **Dashboard**, built as FranklinWH Modbus Bridge's: power flow, AC power, the battery's state of charge, solar inputs, the battery, lifetime energy and live points. The top bar shows grid, solar, home and battery, with arrows for the direction.

1. **Sources:** the **SunSpec** button shows each value's source point next to its label; the page remembers the choice. Hovering over a value shows it too.
2. **No value:** a value the device has not given shows "—", never 0. A card whose points the device does not have is left out, so another SunSpec device shows the cards it can fill. A plain inverter (SunSpec models 101–103 and 120) fills AC Power from its inverter model, and its solar power and energy from the baseline rules (Quirks tab, set `baseline-sunspec`). Its chart has a Solar line only: grid, home and battery need points it does not have.
3. **Device unreachable:** a red banner says so. The cards keep the last reading, greyed, with "Last reading HH:MM (N m ago)"; battery and grid say "Unknown (offline)". Before any reading, every value is "—".
4. **Grid pill:** the grid mode (Grid Following, Grid Forming or PV Clipped) from SunSpec `701.DERMode`, as FranklinWH Modbus Bridge reads it. It shows only when the device gives that point.
5. **Power History:** a live chart of battery, grid, solar and home power at the bottom, as FranklinWH Modbus Bridge draws it. The page keeps the last 180 readings, from when it was opened; a reload starts again. The background is shaded by operating mode. **Overlays** adds SoC, ambient and cabinet temperature; **Export** saves the readings as CSV or JSON; **Expand** opens a large view. While the device is unreachable the chart shows a gap. Longer ranges (hours to days) need stored history, which comes later.

![Dashboard](../images/install/ui-dashboard.png)

The **Explorer** tab has the device's points, grouped by SunSpec model. This is the full view: address, type, PICS status, certified value and range for each point:

![Full view of model 702](../images/install/ui-full-702.png)

The simple view shows only the points Home Assistant enables by default:

![Simple view](../images/install/ui-simple.png)

The **Quirks** tab has a list of kinds on the left, each with its count: quirk sets, quirks, raw readings, rules, constants and write quirks (on a phone, a row of buttons). Each item is one short row: its id, the point it is about, its state (active, switched off, overridden, failing) and the first line of its reason. Open a row to see everything: the set and layer, the point, the register or formula, the full reason and the source. A set's match is written in words, for example "Made by FranklinWH, firmware V12R02B60D00 to V12R02B60D00". The filter searches every field, and the counts on the left show how many of each kind match:

![Quirks tab](../images/install/ui-quirks.png)

The **Logs** tab is built on FranklinWH Modbus Bridge's App log (level chips, filters, Auto, export, paging), with five sub-tabs; Modbus, Integrations and Audit are this bridge's own:

1. **App log:** every line the bridge has logged, newest first; the latest 2,000 are shown. The level chips show counts and filter by level; search, level and source narrow it further. **Auto** fetches new lines at each refresh. **Export text** and **Export JSON** save the lines the filter shows, with serials and IP addresses masked, ready to attach to an issue.
2. **Modbus:** the same, only the Modbus lines (polling, discovery, the Modbus library).
3. **Integrations:** the same, only the MQTT lines.
4. **Writes:** every write, refusal and change of "Allow writes" (the control log; needs `--settings`).
5. **Audit:** changes to your own quirks.

With `--settings`, the App log, Modbus and Integrations lines are also kept in `modbus-bridge.db` in the settings folder, the newest 50,000, as both sibling bridges keep theirs in SQLite: they survive a restart, the tab shows the lines from before it, and **Export** covers them all. Without `--settings`, a restart clears them.

The **Settings** tab has an **MQTT** section. Without `--mqtt` it says MQTT is off and how to turn it on. With it, it shows the broker (never the password), the topic and discovery prefixes, and for each device whether it is connected, since when, the messages sent, the last publish, reconnects and the last error. The settings are changed with the `--mqtt` options for now.

The **Home Assistant** tab lists every entity this bridge sends Home Assistant for the device, built by the publisher's own code: entity name, point, unique id, device class and state class, unit, decimals, whether it is enabled by default, and the state sent now. **Show topics** adds the MQTT topics. Filter by text, or show only the entities enabled or disabled by default, the diagnostic ones, or those with no value now (unavailable in HA). The HA device it belongs to is shown at the top.
