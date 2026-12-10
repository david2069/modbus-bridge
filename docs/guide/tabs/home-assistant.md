# Home Assistant

Part of the [install guide](../../../INSTALL.md). Back to [the web page](../web-page.md).

The **Home Assistant** tab lists every entity this bridge sends Home Assistant for the device, built by the publisher's own code: entity name, point, unique id, device class and state class, unit, decimals, whether it is enabled by default, and the state sent now. **Show topics** adds the MQTT topics. Filter by text, or show only the entities enabled or disabled by default, the diagnostic ones, or those with no value now (unavailable in HA). The HA device it belongs to is shown at the top.

With `--settings`, two more rows show the device's **Last Command** and **Last Command Result** with the state sent now ([Home Assistant (MQTT)](../home-assistant.md#last-command-and-last-command-result)).
