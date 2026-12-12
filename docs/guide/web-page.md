# The web page

Part of the [install guide](../../INSTALL.md).

Open <http://127.0.0.1:8080/> (or `/ui`). With Security on ([Security](../../INSTALL.md#security)), paste the token when the page asks.

It has six tabs, each for the device chosen on the left:

1. [Dashboard](tabs/dashboard.md): power flow, the battery, solar, energy and a live chart.
2. [Explorer](tabs/explorer.md): every point, grouped by SunSpec model.
3. [Quirks](tabs/quirks.md): the quirk sets, quirks, raw readings, rules, constants and write quirks in use.
4. [Home Assistant](tabs/home-assistant.md): every entity this bridge sends Home Assistant.
5. [Logs](tabs/logs.md): the bridge's log, the writes and the audit of your own quirks.
6. [Settings](tabs/settings.md): Allow writes, the Modbus client, MQTT and the points that may be written.

The sidebar's foot shows the bridge's version and links to GitHub, the docs and **Issues** (report a bug here, not to your device's maker). **Collapse** (or the logo) shrinks the sidebar to icons, which are named when you hover over them; **»** or the logo opens it again. This browser remembers the choice.

On a phone (up to 699 px wide) the tabs are in a bar at the bottom of the screen instead of the sidebar; when they don't all fit, **More** opens the rest and a link to the API docs. Settings → This browser → **Navigation** keeps the sidebar or the bottom bar whatever the width.

Everything here can also be done without a browser: [Without the web page](without-web-page.md).
