# Third-party notices

This project is MIT-licensed (see `LICENSE`). It includes the work below, under its own licence.

## 1. SunSpec model definitions

- Repo: <https://github.com/sunspec/models>
- Path: `json/model_*.json`
- Commit: `90b4a331dcca1d6eac69c1bead952fddcc5852e0` (2026-08-20)
- Licence: Apache License 2.0. The full text is in `src/modbus_bridge/sunspec_models/LICENSE`.
- Copyright: the repo states no copyright line. The SunSpec Alliance publishes it.
- Where it is used here: `src/modbus_bridge/sunspec_models/json/`, unmodified. `src/modbus_bridge/sunspec_models/generated/` is generated from those files by `scripts/generate_sunspec_models.py`, using the generator in modbus-connection (below).

## 2. modbus-connection

- Repo: <https://github.com/home-assistant-libs/modbus-connection>
- Licence: Apache License 2.0
- Where it is used here: a runtime dependency (`>=4.12.7,<5`), not copied. Its SunSpec generator produced the files in `src/modbus_bridge/sunspec_models/generated/`.

## 3. FranklinWH SunSpec PICS (certificate SM-000028)

- Source: published by the SunSpec Alliance, <https://sunspec.org/wp-content/uploads/2009/03/UPDATED_FranklinWH_Modbus_PICS_SM-000028.xlsx>. Certificate: <https://sunspec.org/wp-content/uploads/2024/04/Franklin-WH-Certificate-SM000028.pdf>.
- File checked: SHA-256 `7ee9cfd55f54121167531efc8e11ea3581449a945675c281a514427270142336`.
- Where it is used here: `src/modbus_bridge/pics_profiles/SM-000028.json`, made by `scripts/convert_pics.py`. Only the product fields and, for each point, whether it is implemented are kept. The spreadsheet itself is not included, and nothing from its "Testing Info" sheet is copied.

## 4. franklinwh-modbus (FranklinWH register knowledge)

- Repo: <https://github.com/david2069/franklinwh-modbus>
- Path: `docs/FRANKLINWH_MODBUS_EXTENSIONS.md`
- Commit: `028498126d83c58facdd764b923fe644f3446147` (2026-11-03)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/quirk_sets/franklinwh.json`. Register addresses, types, units, evidence notes and the 15507 and 15016 values are restated as data. No code is copied.
- Also: path `docs/FRANKLINWH_SUNSPEC_QUIRKS.md` ("Firmware difference: the 40000 mirror"), commit `3a6818e1985f72658a66e286c13cf74d247c7dc9` (2026-12-03), and `src/franklinwh_modbus/firmware_quirks.json` (`pdu_40000_write_response_address`). Used for the write quirk `fwh-w-base0` in the same file: the aGate answers a write at 40000+ with the base-0 address. Restated as data; no code is copied.
- Also: path `src/franklinwh_modbus/registers/franklinwh_17000.json`, commit `1e518ab74f2c133caca20e477b0067a46dca37f0` (2026-12-04): the addresses, types, scales, units and value meanings of 17022–17027 (DispEna, DispMod, DispW, DispTmOut, DispSoC), with their point names. Used for the readings `fwh-r-disp-*` and the rule `fwh-n12-dispatch` in the same file, and the Dashboard's Battery Dispatch card (#110). Restated as data; franklinwh-modbus is not a dependency, and no code is copied.

- Also: path `src/franklinwh_modbus/controller.py` `dispatch_source()`, commit `b162afa0c2d9164b8dbe73e61a5f04cfc9eae721` (develop, 2026-12-16): which path is on (17022 alone for the extensions; a path that is on is named even when the other could not be read; not known when a path that is off could not be read), and M704's command (WSetMod 1: WSet watts, else WSetPct; > 0 discharging). Restated as data in the rule `fwh-n12-dispatch` and in the Battery Dispatch card (#110); no code is copied.

## 18. franklinwh-direct-connect-bridge (the Battery Dispatch card's words)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/battery_control.py` `source_text`, and `static/js/app.js` `remoteForcePill`, `remoteForceText` (commit `739fe951271e3a6bbdd44b976d2c7e8bc2bbd8c7`)
- Also: "Dispatch active (source unknown)" for 15016 = 6 with neither flag set, and no "VPP", as agreed with that repo's session on 2026-12-14, with its measurements on one site (V12R02B65D00), relayed on #105.
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` and the rule `fwh-n12-dispatch` (#110): the path names (Modbus extensions, Modbus SunSpec, both) and the command's form ("Force Charge 5000 W, target 80%"). No code is copied. Not taken: the Release button (this card is read only) and "sent by another controller".

## 5. hilman2/ha-sunspec2 (FranklinWH rules)

- Repo: <https://github.com/hilman2/ha-sunspec2>
- Paths: `custom_components/sunspec2/vendors/franklinwh.py`, `custom_components/sunspec2/franklinwh_controls.py`
- Commit: `cb91e42205baba3d28cd4a381cf45e1e93b83c3e`
- Licence: MIT. Copyright (c) 2021 cjne (original ha-sunspec); Copyright (c) 2026 Manuel (ha-sunspec2 fork and rewrite); Copyright (c) 2026 david2069 (FranklinWH register knowledge and control sequences).
- Where it is used here: `src/modbus_bridge/quirk_sets/franklinwh.json`. Rules R1–R3 (battery state with the resting InvSt values and 50 W band, the home-load choice between 16000 and 15506, the rating fix below 1000 W) and the signed PV powers are restated as rules and constants. No code is copied.

## 6. franklinwh-modbus-bridge (the web page's dashboard)

- Repo: <https://github.com/david2069/franklinwh-modbus-bridge>
- Paths: `src/franklinwh_bridge/templates/tabs/dashboard.html`, `src/franklinwh_bridge/static/css/design-system.css`, `src/franklinwh_bridge/modbus/poller.py` (the M714 energy counters)
- Commit: `83fbeed418a48b74a57f2facb4f4a438d4f67299`
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html`. The dashboard's layout, card names, row names, colours and state words (Generating, Discharging, Importing…) are followed; the markup and code are written anew, without Alpine or Tailwind. The grid power is SunSpec 701.W, as in franklinwh-modbus `src/franklinwh_modbus/controller.py` (commit `20f117eae1bb088796087e7027cdab6e022a8bc7`).

  The bridge's own Home Assistant device (`src/modbus_bridge/bridge_device.py`: "Bridge heartbeat" and "Bridge problem", their names, topics and classes; not the problem's JSON shape, see #45) follows `src/franklinwh_bridge/publish/bridge_device.py` at commit `22a050b`; written anew.

  The Power History card (Live) follows `templates/tabs/dashboard.html:1091-1260`, `static/js/dashboard_tab.js` (the live buffer of 180 samples, the line colours, the operating-mode shading and grid-mode lines, the CSV and JSON export) and `static/js/app.js:113-149` (the mode colours), at commit `22a050b`; written anew without Alpine.

## 7. Chart.js

- Repo: <https://github.com/chartjs/Chart.js>, version 4.4.7, the file `dist/chart.umd.js`, taken unchanged from franklinwh-modbus-bridge `src/franklinwh_bridge/static/js/chartjs-4.4.7.umd.min.js` (commit `22a050b`). SHA-256 `42f4dbfe70c430ffc22c7128f36cae8d599cac90b8cd37c8f42a59e565e5deb7`.
- Licence: MIT. "(c) 2024 Chart.js Contributors", as the file's header says; the header is kept.
- Where it is used here: `src/modbus_bridge/ui/chart-4.4.7.umd.min.js`, served by the bridge at `/ui/chart.js` for the dashboard's Power History chart.

## 8. franklinwh-direct-connect-bridge (Home Assistant display precision)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Path: `src/franklinwh_direct_connect_bridge/publish/entities.py` (`display_precision`, after its issue #114)
- Commit: `69cc898c93b8f46c8414fe94efa1a731dd469ecd`
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `HA_PRECISION` in `src/modbus_bridge/mqtt_publisher.py`: the idea and Direct Connect's decimals for SoC, °C, V, W, ms, kWh and Hz, extended here to more units and to every %; written anew.

## 9. franklinwh-direct-connect-bridge (the add-on icon and the web page icon)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `tools/make_addon_icons.py` (commit `71f6d6ca2cf5353d974805f408b3115ea6c86308`); the inline icon in `src/franklinwh_direct_connect_bridge/templates/index.html` (commit `baec0cc80d9aece09b3ed6c535830b0e31e3b710`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `tools/make_addon_icons.py`, which draws `addon/icon.png` and `addon/logo.png` (the same green badge and white bolt; only the default output folder differs), and the `<link rel="icon">` in `src/modbus_bridge/ui/index.html`, taken unchanged. The owner's choice (#70). The add-on's `addon/CHANGELOG.md` follows franklinwh-modbus-bridge `addon/CHANGELOG.md` (commit `4049fa9`), and its check that the newest entry is the add-on's version follows that repo's `tests/unit/test_addon_release.py`.

## 10. franklinwh-direct-connect-bridge (the web page's bottom tab bar on phones)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/templates/partials/bottom-nav.html` (commit `b751689acc27d4c7a59237efdf0767e84c827e75`); `src/franklinwh_direct_connect_bridge/static/js/app.js` lines 433-523 (`barMax`, `barTabs`, `overflowTabs`, `_computeNarrow`, `setNavLayout`) and the Navigation choice in `templates/tabs/settings.html` (commit `4843cf2d3fcf707667103ac080ec91fe87594823`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `layoutNav()` and the bottom bar and More sheet in `src/modbus_bridge/ui/index.html` (#82): the 699 px cut-off, about 64 px a slot with at least 4, More as the last slot, the sheet in 3 columns with Back under More, the API docs link in the sheet, and the three Navigation choices with their wording. Rewritten without Alpine.js or Tailwind, in this page's colours.

## 11. franklinwh-direct-connect-bridge and franklinwh-modbus-bridge (the sidebar's icon rail and footer)

- Repos: <https://github.com/david2069/franklinwh-direct-connect-bridge>, <https://github.com/david2069/franklinwh-modbus-bridge>
- Paths: Direct Connect `src/franklinwh_direct_connect_bridge/templates/partials/sidebar.html` (commit `b751689acc27d4c7a59237efdf0767e84c827e75`) and `static/js/app.js` `setSidebar`, `toggleSidebar`, `initSidebar` (commit `4843cf2d3fcf707667103ac080ec91fe87594823`); FranklinWH Modbus Bridge `src/franklinwh_bridge/templates/partials/sidebar.html` footer (commit `256d8e076e921937422c8663b9f7414057f8ecab`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: the rail in `src/modbus_bridge/ui/index.html` (#84): 56 px of icons, the logo, Collapse and Expand that switch it, the tip beside the rail, kept in the browser only from 700 px wide and collapsed on a phone-sized window (Direct Connect); the footer's GitHub · Docs · Issues links with their tips and the version (FranklinWH Modbus Bridge). Rewritten without Alpine.js or Tailwind, in this page's colours.

## 12. franklinwh-direct-connect-bridge (the top bar's tab title, Refresh and theme switch)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/templates/partials/topbar.html` (the title, the gateway chip shown with one gateway, Refresh and the theme toggle with their icons) and `static/js/app.js` `setTheme`, `toggleTheme` (commit `61af296c7a80a015908cad5327d85bdd8930af0e`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: the top bar in `src/modbus_bridge/ui/index.html` (#90). Rewritten without Alpine.js or Tailwind, in this page's colours. One difference: Direct Connect starts dark; this page follows the system's setting until a theme is picked, and Settings can go back to it.

## 13. franklinwh-direct-connect-bridge (Settings' sub-tabs and links to a tab)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Path: `src/franklinwh_direct_connect_bridge/static/js/app.js` `settingsSub` and `openFromHash` (commit `61af296c7a80a015908cad5327d85bdd8930af0e`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` (#92): the Settings sub-tab kept in the browser, and `#tab/section` read once at load or when it changes, then cleared. Rewritten without Alpine.js, drawn as this page's Logs sub-tabs.

## 14. franklinwh-direct-connect-bridge (messages in the corner and the confirm dialog)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/static/js/app.js` `toast`, `confirmDialog`, `confirmResolve`, and the toast list and confirm dialog in `templates/index.html` (commit `61af296c7a80a015908cad5327d85bdd8930af0e`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` (#96). Rewritten without Alpine.js or Tailwind, in this page's colours. Differences: an error stays until it is closed (Direct Connect's go after 4 s), and Cancel has the focus.

## 15. franklinwh-direct-connect-bridge (the (?) help tips)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/templates/partials/help.html` and `static/css/design-system.css` `.help`, `.help-tip`, `.help-pop` (commit `61af296c7a80a015908cad5327d85bdd8930af0e`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` (#98): hover opens where there is a mouse, a click while hovering keeps it, a tap toggles, a click outside closes; on a phone a strip above the bottom bar. Rewritten without Alpine.js, in this page's colours; added here: Escape closes it, and an open tip stays open when the tab redraws.

## 16. franklinwh-direct-connect-bridge (the progress dialog for the Modbus client's actions)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/static/js/app.js` `trackCommand`, `cmdProgress`, `closeCmdProgress`, `retryCommand` (commit `aa3c0c4196bbd12b558f7d984901435542851481`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` (#100): one line per step, a seconds counter, a time limit that is reported as not confirmed, Try again only on a press, and the result as a toast when closed early. Rewritten without Alpine.js, in this page's colours and in the confirm dialog's box. Differences: done means the device's state from `/devices` (live, or paused), not an aGate read-back; the limit is 60 s; the note shows the device's state while waiting.

## 17. franklinwh-direct-connect-bridge (Customise: the Dashboard cards and the top bar)

- Repo: <https://github.com/david2069/franklinwh-direct-connect-bridge>
- Paths: `src/franklinwh_direct_connect_bridge/static/js/app.js` `dashCardDefaults`, `dashCardList`, `dashOrder`, `toggleDashCard`, `moveDashCard`, `resetDashCards`, `_topbarDefaults`, `topbarShow`, and the customise dialog in `templates/index.html` (commit `aa3c0c4196bbd12b558f7d984901435542851481`)
- Licence: MIT. Copyright (c) 2026 david2069.
- Where it is used here: `src/modbus_bridge/ui/index.html` (#103): cards shown or hidden and moved up or down, top bar items shown or hidden, the device and connection status locked, kept per browser, Reset. Rewritten without Alpine.js, in this page's colours and the confirm dialog's box. Differences: opened from Settings → This browser; no sidebar part (no tab can be hidden); top bar items are shown or hidden, not reordered.
