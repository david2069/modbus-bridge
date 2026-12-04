# The web page

Part of the [install guide](../../INSTALL.md).

Open <http://127.0.0.1:8080/> (or `/ui`). With Security on ([Security](../../INSTALL.md#security)), paste the token when the page asks.

It opens on the **Dashboard**, built as Modbus Bridge's: power flow, AC power, the battery's state of charge, solar inputs, the battery, lifetime energy and live points. The top bar shows grid, solar, home and battery, with arrows for the direction.

1. **Sources:** the **SunSpec** button shows each value's source point next to its label; the page remembers the choice. Hovering over a value shows it too.
2. **No value:** a value the device has not given shows "—", never 0. A card whose points the device does not have is left out, so another SunSpec device shows the cards it can fill.
3. **Device unreachable:** a red banner says so. The cards keep the last reading, greyed, with "Last reading HH:MM (N m ago)"; battery and grid say "Unknown (offline)". Before any reading, every value is "—".
4. **Grid pill:** the grid mode (Grid Following, Grid Forming or PV Clipped) from SunSpec `701.DERMode`, as Modbus Bridge reads it. It shows only when the device gives that point.

![Dashboard](../images/install/ui-dashboard.png)

The **Explorer** tab has the device's points, grouped by SunSpec model. This is the full view: address, type, PICS status, certified value and range for each point:

![Full view of model 702](../images/install/ui-full-702.png)

The simple view shows only the points Home Assistant enables by default:

![Simple view](../images/install/ui-simple.png)

The Quirks tab lists every quirk with its reason and source, and whether it applies to this device:

![Quirks tab](../images/install/ui-quirks.png)
