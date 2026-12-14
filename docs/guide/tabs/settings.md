# Settings

Part of the [install guide](../../../INSTALL.md). Back to [the web page](../web-page.md).

The **Settings** tab is for the device chosen on the left. It has five sub-tabs; the browser remembers the one you had open, and a link opens one directly, for example `/ui#settings/mqtt` (`writes`, `client`, `mqtt`, `writable`, `browser`):

1. **Writes → Allow writes:** a tick box and a reason, kept in the control log. "Now …" says where the current value comes from. Saved here, it takes precedence over `--allow-writes`. Without `--settings` it cannot be changed here, and the tab says so ([Writes](../writes.md)).
2. **Modbus client:** its state (on, or paused until when, by whom and since when), **Pause for 15 min**, **30 min**, **1 h** or **Pause until** a time, **Resume now** while paused, **Restart**, and a reason kept in the control log. Devices that share the connection (units behind one gateway) are named; they pause and resume with it. Needs `--settings` ([Pause, resume and restart](../pause.md)).
3. **MQTT.** Without `--mqtt` it says MQTT is off and how to turn it on. With it, it shows the broker (never the password), the topic and discovery prefixes, and for each device whether it is connected, since when, the messages sent, the last publish, reconnects and the last error. The settings are changed with the `--mqtt` options for now.
4. **Write list → Points that may be written:** each point on the write list with its label, the value now, what is allowed (the range or the options), and whether this device has it.
5. **This browser → Navigation:** **Auto (by screen width)** shows the bottom tab bar on phones (up to 699 px wide) and the sidebar on wider screens; **Sidebar only** and **Bottom bar only** keep one whatever the width. Kept in this browser only, not on the bridge.
6. **This browser → Theme:** **System** follows your device's light or dark setting; **Dark** and **Light** keep one. The switch in the top bar picks Dark or Light. Kept in this browser only.
7. **This browser → Customise…:** which Dashboard cards show and in what order (**↑** and **↓**), including Power History, and which top bar items show: the power dots, **SunSpec**, the Fetched time, **Refresh** and the theme switch. The device and the connection status always show. Changes apply at once; **Reset** goes back to all shown, in the usual order. Kept in this browser only.
