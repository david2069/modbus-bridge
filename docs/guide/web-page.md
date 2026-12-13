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

The top bar names the open tab and shows the device (with its state), whether the page reached the bridge, and when it last fetched. **Refresh** fetches now; otherwise the page fetches at the device's interval. The sun or moon switches between light and dark; until you use it, the page follows your device's setting.

On a phone (up to 699 px wide) the tabs are in a bar at the bottom of the screen instead of the sidebar; when they don't all fit, **More** opens the rest and a link to the API docs. Settings → This browser → **Navigation** keeps the sidebar or the bottom bar whatever the width.

A small **(?)** beside a setting explains it: hover over it with a mouse, or tap it on a phone.

A link can open a tab directly: `/ui#logs`, or a part of Settings such as `/ui#settings/mqtt`.

Everything here can also be done without a browser: [Without the web page](without-web-page.md).
