# Quirks

Part of the [install guide](../../../INSTALL.md). Back to [the web page](../web-page.md).

The **Quirks** tab has a list of kinds on the left, each with its count: quirk sets, quirks, raw readings, rules, constants and write quirks (on a phone, a row of buttons). Each item is one short row: its id, the point it is about, its state (active, switched off, overridden, failing) and the first line of its reason. Open a row to see everything: the set and layer, the point, the register or formula, the full reason and the source. A set's match is written in words, for example "Made by FranklinWH, firmware V12R02B60D00 to V12R02B60D00". The filter searches every field, and the counts on the left show how many of each kind match:

![Quirks tab](../../images/install/ui-quirks.png)

Your own quirks are added through the API ([The API](../api.md)); their changes are listed on Logs → Audit ([Logs](logs.md)).
