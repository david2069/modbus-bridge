# The web page

Part of the [install guide](../../INSTALL.md).

Open <http://127.0.0.1:8080/> (or `/ui`). With Security on ([Security](../../INSTALL.md#security)), paste the token when the page asks.

It opens on the **Dashboard**, laid out as Modbus Bridge's: power flow, AC power, the battery's state of charge, solar inputs, the battery, lifetime energy and live points. Each value shows its source point when you hover over it. A value the device has not given shows "—", never 0. A card whose points the device does not have is left out, so another SunSpec device shows the cards it can fill.

![Dashboard](../images/install/ui-dashboard.png)

The **Explorer** tab has the device's points, grouped by SunSpec model. This is the full view: address, type, PICS status, certified value and range for each point:

![Full view of model 702](../images/install/ui-full-702.png)

The simple view shows only the points Home Assistant enables by default:

![Simple view](../images/install/ui-simple.png)

The Quirks tab lists every quirk with its reason and source, and whether it applies to this device:

![Quirks tab](../images/install/ui-quirks.png)
