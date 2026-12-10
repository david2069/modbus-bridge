# Logs

Part of the [install guide](../../../INSTALL.md). Back to [the web page](../web-page.md).

The **Logs** tab is built on FranklinWH Modbus Bridge's App log (level chips, filters, Auto, export, paging), with five sub-tabs; Modbus, Integrations and Audit are this bridge's own:

1. **App log:** every line the bridge has logged, newest first; the latest 2,000 are shown. The level chips show counts and filter by level; search, level and source narrow it further. **Auto** fetches new lines at each refresh. **Export text** and **Export JSON** save the lines the filter shows, with serials and IP addresses masked, ready to attach to an issue.
2. **Modbus:** the same, only the Modbus lines (polling, discovery, the Modbus library).
3. **Integrations:** the same, only the MQTT lines.
4. **Writes:** every write, refusal and change of "Allow writes" (the control log; needs `--settings`). **Export CSV** and **Export JSON** download it, with serials and IP addresses masked ([Writes](../writes.md)).
5. **Audit:** changes to your own quirks.

With `--settings`, the App log, Modbus and Integrations lines are also kept in `modbus-bridge.db` in the settings folder, the newest 50,000, as both sibling bridges keep theirs in SQLite: they survive a restart, the tab shows the lines from before it, and **Export** covers them all. Without `--settings`, a restart clears them.
