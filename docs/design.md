# modbus-bridge baseline design

Status: P0, agreed by the owner on 2026-11-03 (decisions D1–D5). Nothing is built yet.

Items are numbered so they can be referred to by number.

## 1. Goals

1. **Full SunSpec support.** Read every SunSpec model a device offers. Publish each point with its standard SunSpec name, units and meaning.
2. **Raw register maps as a first-class source.** Some makers are not fully SunSpec, such as Sigenergy and the GoodWe hybrids. For these, the maker's register map is defined as data: address, type, scale, word order and sign. It goes through the same quirks, neutral labels and evaluator as SunSpec data.
3. **One library for both:** `modbus-connection`, from Home Assistant's library group. It handles raw reads and writes, decoding, declarative register maps and SunSpec scanning.
4. **Quirks on top.** Where a maker or firmware does not follow SunSpec, a quirk corrects it. A quirk can change the scale, sign, unit or label, hide a point, or add a reading.
5. **Identify by Model 1.** The manufacturer (Mn), model (Md), options (Opt), firmware (Vr) and serial (SN) decide which vendor definition and quirks apply.
6. **Vendor-neutral labels** for readings outside SunSpec, so every maker's version looks the same.
7. **Import hilman2's quirks** as data, credited to their source.
8. **Every quirk is visible.** Each one is logged, shown with its source, and can be switched off.

### Target site (scope)

- The design targets the simple, common setup: **one battery system**, perhaps with AC-coupled or DC (MPPT) solar, often neither.
- We do not aim to cover every maker. A maker gets a quirk set only when there are users for it. Every other device runs on baseline SunSpec.
- Sites with several batteries, several inverters or many meters are out of scope until someone needs them.

## 2. How a device is handled

```mermaid
flowchart TD
  A[Connect to Modbus TCP server: host, port, unit id] --> B[Find SunSpec start: 40000 / 0 / 50000, 'SunS']
  B --> C[Read Model 1: Mn, Md, Opt, Vr, SN]
  C --> D{Vendor definition matches Mn?}
  D -- no --> E[Baseline SunSpec only]
  D -- yes --> F{Model matches Md / Opt?}
  F --> G{Firmware matches Vr range?}
  G --> H[Build quirk set: baseline, vendor, model, firmware, user]
  E --> I[Walk the model chain]
  H --> I
  I --> J[Read each model, apply scale factors]
  J --> K[Apply quirks: scale, sign, unit, label, hide]
  K --> L[Read vendor raw registers, map to neutral labels]
  L --> M[Publish; each quirk shown with its source]
  M --> J
```

Quirks are applied in layers, lowest first. A later layer adds to an earlier one or overrides it.

| # | Layer | Matched on | Example |
|---|---|---|---|
| L1 | Baseline SunSpec | Always | A PV inverter (M120 DERTyp 4): its M101–103 W is solar power. Shipped as `quirk_sets/baseline-sunspec.json`, always loaded |
| L2 | Vendor | Model 1 Mn | FranklinWH: extension registers 15500+ and 16000+ |
| L3 | Model | Md, Opt | FranklinWH aGate vs aGate X |
| L4 | Firmware | Vr range | V12: WSetPct accepts only 0 to 10 % |
| L5 | User | One site | A user's own correction, shown as theirs |

## 2a. Adding a device

```mermaid
flowchart TD
  A[User enters host and port] --> B[Scan for SunSpec on likely unit ids]
  B -- found --> C[Read Model 1]
  C --> D{Maker and model in the catalogue?}
  D -- yes, has raw maps --> M1[Mode: SunSpec + raw]
  D -- yes, SunSpec only --> M2[Mode: SunSpec]
  D -- no --> M2
  B -- not found --> E[Probe each maker's identifying registers]
  E -- one match --> F[Show what was found; user confirms]
  E -- none or unsure --> G[Ask the user: type, brand, model]
  F --> M3[Mode: raw]
  G --> M3
  M1 --> H[User confirms, then first read]
  M2 --> H
  M3 --> H
```

The device catalogue is data, with one entry for each maker and model:

| # | Field | Example |
|---|---|---|
| C1 | Maker, model, and the Model 1 text that matches them | FranklinWH aGate: Mn starts "FranklinWH", Md starts "agate" |
| C2 | Device type: battery, solar inverter, hybrid (both), meter or other | aGate: battery system |
| C3 | Mode: SunSpec, SunSpec + raw, or raw | FranklinWH: SunSpec + raw |
| C4 | How to identify it without SunSpec: the registers to probe and the values that confirm a match | A maker's model-code register |
| C5 | Connection defaults: port, unit id, word order, gap between requests, one client only | aGate: 502, unit 1, one client; Kostal: 1502, unit 71 |
| C6 | Which raw maps and quirk layers apply | FranklinWH extensions |

- The user always sees what was found and confirms it.
- An unknown device still works in SunSpec mode, as a generic battery, solar inverter or hybrid.
- **Raw probe identity (P2).** For a device without SunSpec, the C4 probe fills the same identity fields that Model 1 gives: manufacturer, model, options, firmware and serial. A field the maker's registers do not give stays empty, never guessed (rule 8). Each field records where it came from: Model 1, a probed register, or the user. The vendor, model and firmware quirk layers (L2–L4) then match a raw device exactly as they match a SunSpec one.
- Each unit id on the same address is its own device, and all share one connection that takes turns (D5).

## 2b. Quirks: when they take effect, and the user's own quirks

| # | Kind | Takes effect |
|---|---|---|
| Q1 | Shipped quirks (L2–L4) | When the app is updated, on the restart that the update causes. There are no quirk downloads between releases. |
| Q2 | User quirks (L5) | At the next reading after the user saves, with no restart. |
| Q3 | Firmware change | Model 1 is read on every connect. A new firmware rebuilds the quirk set at once, and the user is told which quirks now apply. The same device is the same serial and model; the maker name may change with firmware (the aGate reports two), so a quirk set can list several maker names, matched exactly. Without a serial, the maker is compared too. Any other device at the address is refused. |
| Q4 | Effect on HA | A new reading creates an entity. A hidden one is removed cleanly. A change of unit or scale to an existing reading warns the user first. |

User quirk lifecycle:

| # | Step | What happens |
|---|---|---|
| U1 | Create | Pick what to change and give a reason. The reason is required. |
| U2 | Check before saving | The quirk may only use allowed fields and sensible ranges. It must not clash with another user quirk, and its derived rules must not loop. Any new register gets a test read. |
| U3 | Preview | The current value is shown next to the new one, with what changes in HA. |
| U4 | Activate | Active from the next reading. The reading is marked "user quirk" with the reason. |
| U5 | Edit | The same checks and preview as creating. Each edit is a new version, and the previous one is kept. |
| U6 | Switch off | Any quirk, user or shipped, can be switched off without being deleted. The reading falls back to the layer below. |
| U7 | Remove | The quirk is deleted and the reading falls back to the layer below. Any entity it added is removed cleanly. |
| U8 | Audit | Every change is logged: when, who, which device, before and after, and the reason. The log is shown in the UI and can be exported. Support info lists the active user quirks. |
| U9 | Errors while running | A failing quirk gives no value, never a guess or a silent fallback. The error is logged, and the quirk is shown as failing until the user acts. |
| U10 | App update | User quirks are kept. If a shipped quirk now covers the same reading, the user's quirk still wins and the user is told. |
| U11 | Share | A user quirk can be exported with its reason and evidence, as a proposal for a shipped quirk. |

### Shipped quirk lifecycle (draft for review, owner 2026-11-16)

Many quirks are true only for one maker, model, firmware or country. Example: the reference aGate (firmware V10R01B04D00) gives the model 705 volt-var curve points as 207, 220, 240 and 258 in a field whose unit is percent of nominal voltage; they are the Australian volt-var points in volts. Nothing here is built yet.

| # | Step | What happens |
|---|---|---|
| S1 | Add | A quirk starts from evidence: our own measurement (an emulator baseline or a scan the owner arranged), a public document, or another project's public quirk list, credited (rule 10). Never unpublished vendor material (rule 5). |
| S2 | Scope | Each quirk names the makers, models and firmware it was seen on, and the country or grid setting when that matters. The scope is what was seen, never wider. |
| S3 | Source | Each quirk records its source (repo, path and commit, or scan file and date) and the evidence: the raw values and what they should be. |
| S4 | Verify | Each quirk is marked *verified* (we measured it on a device in scope) or *reported* (from another project, not measured by us). The UI shows which. |
| S5 | Device outside scope | The quirk is not applied. The device's own value is shown as read, marked "not verified" for this quirk (owner, 2026-11-17). A raw value a client asks for is always returned as read: a quirk never hides it (`GET /api/v1/devices/{id}/registers`, step 22). |
| S6 | Retire | When a firmware fixes the fault, the scope is closed at the last firmware it was seen on. The quirk is kept, with its history, for devices still on older firmware. |
| S7 | User settings | Some fixes need a fact the device does not report in public registers. Such a fact is a setting the user enters, not read from private registers. First case: battery type and count for R3 (owner, 2026-11-16). Without the setting, the rating has no value, never 0 (rule 8). |

## 2c. Modular design (D6, D7)

Two parts joined by a REST API that is always on. Optional modules can be switched on or off. Home Assistant is fed through MQTT Discovery (D8). Changes are pushed by server-sent events (D9). Writes from modules come in their own phase after P2 (D10).

```mermaid
flowchart LR
  DEV[(Modbus TCP device<br/>battery / inverter)]

  subgraph P1[Part 1: Device model]
    CONN[One connection per server<br/>modbus-connection]
    DISC[Discovery<br/>SunSpec scan, Model 1]
    CAT[Catalogue as data<br/>SunSpec models, PICS profiles,<br/>vendor raw maps]
    IMP[Implemented points<br/>PICS, else discovered]
    QUIRK[Quirk layers L1–L5]
    EVAL[Evaluator<br/>constants and rules, with trace]
  end

  API{{REST API<br/>always on}}

  subgraph P2[Part 2: Bridge]
    HA[HA publisher<br/>MQTT Discovery]
    UI[Web UI]
    subgraph MODS[Optional modules, each on or off]
      SCH[Scheduler]
      BILL[Utility billing]
      NOTE[Notifications]
      VIEW[System viewer]
      DASH[Dashboards]
    end
  end

  MQTT[(MQTT broker)]
  HASS[(Home Assistant)]

  DEV <--> CONN
  CONN --> DISC --> CAT --> IMP --> QUIRK --> EVAL
  EVAL --> API
  API <--> HA <--> MQTT <--> HASS
  API <--> UI
  API <--> MODS
```

How a device is added and then polled:

```mermaid
sequenceDiagram
  actor User
  participant UI as Web UI
  participant API as REST API
  participant DM as Device model
  participant Dev as Device
  participant HA as HA publisher
  participant Mod as Optional module

  User->>UI: Add device (host, port)
  UI->>API: Add device
  API->>DM: Discover
  DM->>Dev: Find SunSpec, read Model 1, walk chain
  DM->>DM: Match catalogue (Mn, Md, Vr)
  alt PICS profile in catalogue
    DM->>DM: Implemented points from PICS
  else no PICS
    DM->>Dev: Read chain several times
    DM->>DM: Implemented points from reads
  end
  DM-->>API: What was found
  API-->>UI: Show it
  User->>UI: Confirm
  loop every poll
    DM->>Dev: Read models and raw registers
    DM->>DM: Apply quirks, run evaluator
    DM-->>API: Values, each with its trace
    API-->>HA: Implemented points only
    API-->>Mod: Values, if the module is on
  end
  Mod->>API: Request a change (e.g. scheduler)
  API->>DM: Checked write
  DM->>Dev: Write
```

## 3. Vendor-neutral labels (non-SunSpec readings)

The FranklinWH sources are from franklinwh-modbus's published documentation.

| # | Label | Meaning | FranklinWH source |
|---|---|---|---|
| N1 | `home_load_power` | Home consumption, W | 16000 (fine) or 15506 (coarse) |
| N2 | `solar_local_power` | Solar on the local inverter, W | 15503 |
| N3 | `solar_remote_power_1`, `_2` | Solar on a remote inverter, W | 15504, 15505 |
| N4 | `solar_total_power` | All solar, W | 15502 |
| N5 | `solar_local_installed`, `solar_remote_installed` | Whether that solar input is fitted | 15500, 15501 |
| N6 | `solar_energy_total`, `solar_local_energy` | Lifetime solar energy, Wh | 15510–11, 15512–13 |
| N7 | `battery_operating_mode` | Self-consumption, time of use, backup, … | 15507: 1 emergency backup, 2 self-consumption, 3 time of use |
| N8 | `battery_reserve_active`, `_self`, `_tou` | Reserve SoC, % | 16001, 15508, 15509 |
| N9 | `battery_inverter_state` | Idle, charging, discharging, fault, … | Not yet defined. hilman2 derives it from M714 DCW and M701 InvSt |
| N10 | `agate_status` (was `grid_connection_status`, #105) | On-grid, off-grid, restarting, dispatch active, … | 15016 (values seen at one site only, unconfirmed) |
| N11 | `battery_power_fine` | Battery power at 1 W resolution | 15013, negative = charging |
| N12 | `battery_dispatch` (#110) | What drives the battery: none, Force (Modbus extensions), Force (Modbus SunSpec), both, dispatch active (source unknown), or unknown (a register could not be read) | 17022 DispEna, M704 WSetEna, 15016 (one site, unconfirmed elsewhere) |

Each label with a fixed set of values (N7, N9, N10) carries a plain-English description for each value. N12 also has N10's and M704's inputs.

## 3a. Constants and derived fields, evaluated at runtime

There is one vendor-independent evaluator in the core. The baseline, vendor, model and firmware layers supply data only: constants and rules. There is no maker-specific code.

- **Constants** are named values with a unit and a source, set per layer. Examples: `battery_idle_band_w = 50`, `coarse_step_w = 100`, `rating_min_plausible_w = 1000`, `rating_scale_fix = 100`.
- **Derived fields:**
  - Each rule has an output label, its inputs (points, raw registers or other labels) and a formula.
  - The formula language is small and fixed: arithmetic, comparisons, `abs`, `min`, `max`, `first` (the first input that has a value), `if … else`, set membership, and lookup tables. No general code is run.
  - A rule may have a `when` condition: false gives no value, and is not an error.
  - Rules are ordered by their dependencies when they load, and a loop is refused.
  - A missing input gives no value, never 0.
  - A rule may remember one flag between polls.
  - Every result carries a trace of its inputs, the constants used and the rule's source.

Examples taken from the FranklinWH quirks:

| # | Output | Rule |
|---|---|---|
| R1 | `battery_inverter_state` | Idle if InvSt is in {0, 1, 6, 7}. Otherwise charging if DCW < −band, discharging if DCW > band, else idle (hilman2) |
| R2 | `home_load_power` | 16000 once it has shown a value that is not a multiple of `coarse_step_w`; until then 15506 (hilman2) |
| R3 | M702 charge/discharge rating | If 0 < value < `rating_min_plausible_w`, then value × `rating_scale_fix` (hilman2; seen on an aGate X with 2 aPower 2) |
| R4 | `agate_status` | Lookup table on 15016 |
| R5 | `battery_operating_mode` | Lookup table on 15507 |

## 4. Makers

### Devices hilman2 lists (README, commit cb91e42)

| # | Maker | Devices | Type | hilman2 |
|---|---|---|---|---|
| H1 | ABB / FIMER / Power-One | Aurora, Trio, UNO, REACT | Solar inverter (REACT: hybrid) | SunSpec only |
| H2 | APsystems | ECU-R/R Pro/C with micro inverters | Micro-inverter gateway | Own quirks |
| H3 | Chint Power Systems | — | Solar inverter | SunSpec only |
| H4 | Delta | Solivia, RPI | Solar inverter | SunSpec only |
| H5 | FranklinWH | aGate with aPower | Battery system | Own quirks |
| H6 | Fronius | Symo, Primo, Eco, Galvo; Symo Hybrid; GEN24, Verto, Tauro | Solar inverter; hybrid | Own quirks |
| H7 | GoodWe | XS, DT, ET | Solar inverter; hybrid (ET) | SunSpec only |
| H8 | KACO | Powador, blueplanet | Solar inverter | SunSpec only |
| H9 | Kostal | Plenticore, PIKO IQ | Hybrid; solar inverter | Own quirks |
| H10 | SAJ | R6-T2 with eSolar AIO3 | Solar inverter | Own quirks |
| H11 | SMA | Sunny Boy, Tripower, Storage, Sunny Island, Smart Energy | Solar inverter; battery inverter; hybrid | Own quirks |
| H12 | SolarEdge | SE, HD-Wave, StorEdge, Energy Hub, Home Hub | Solar inverter; hybrid; meters | Own quirks |
| H13 | Sungrow | SG, SH | Solar inverter; hybrid | SunSpec only |
| H14 | SunPower | — | Solar | SunSpec only |

hilman2 lists no EVSE (car charger).

### Other makers (GitHub survey, 2026-11-03)

| # | Maker | SunSpec | Public documents |
|---|---|---|---|
| M1 | SolarEdge | Yes, plus its own battery and power-control registers. HA core has a `solaredge_modbus` integration. | SunSpec and Power Control technical notes. The battery registers are not public. |
| M2 | Sigenergy | SunSpec certified (SM-000055, "Sigen Inverter") for models 1, 704 and 715 only, which cover identity and control. Readings need Sigenergy's own map. | Certificate and PICS on sunspec.org |
| M3 | GoodWe | The hybrids use GoodWe's own map. Some grid-tied series may offer SunSpec (unverified). | A grid-tied protocol PDF only |
| M4 | Fronius | Yes. Model addresses shift between the float and int+SF settings. Storage is controlled through M124. HA core's `fronius` integration reads SunSpec over Modbus. | GEN24 and Tauro SunSpec maps |
| M5 | SMA | Yes, at unit id = SMA unit + 123 (126 by default). The Tripower X puts model 103 deep in the chain. | SunSpec and SMA Modbus technical documents |

## 5. Phases (one at a time)

| # | Phase | Done when |
|---|---|---|
| P0 | Baseline design | Agreed 2026-11-03 |
| P1 | Read and publish baseline SunSpec: connect, Model 1, every model, standard names | An emulated aGate and one other SunSpec device publish correctly |
| P2 | Quirk layers L2–L5, neutral labels, the evaluator (3a), user quirks (2b) and raw probe identity (C4), with FranklinWH first | FranklinWH extensions show under N1–N11, with every quirk visible; a raw-only emulated device is identified by probe and matched to its quirk layers |
| P2U | A small read-only web UI at `/ui`, served by the bridge: devices, points, quirks and the audit log, from the token-protected API (owner, 2026-11-07). Points are grouped by SunSpec model, with model names from the shipped definitions (step 19). Each point shows its type, access, address (0- or 1-based), PICS status, certified value and Min/Max, with a simple view of the points HA enables by default and a full view of all (step 20). The table fits its page without splitting words, with a frozen Key column (step 21). | The page shows the same values as the API, with missing values shown as missing |
| P2W | Writes from modules through the REST API, limited by the quirk layers (D10) | Each write passes its own test plan against the emulator |
| P3 | Import hilman2's quirk set for a maker, only when users need it, with credit | Each imported set loads and is credited |
| P4 | Takeover of existing integrations | The cjne takeover test is repeated with modbus-bridge |
| P5 | General bridge functions for any supported device, built on modbus-connection: writes and sequences (after P2W), a scheduler, tariffs, alerts and diagnostics. Each is device-neutral and uses the neutral labels (N7, N8), not FranklinWH names. The FranklinWH bridge is one source of ideas, not a target to copy (owner, 2026-11-16) | One function at a time, each agreed first; each works against the emulator and a non-FranklinWH test device |

### Queue Q1–Q6: install, Home Assistant and two-way (draft for review, 2026-12-04)

From a read-only review on 2026-12-02 of how franklinwh-direct-connect-bridge (v0.5.53) and franklinwh-modbus-bridge (v0.2.74) are installed and feed Home Assistant. Ideas only; reused code is credited (D12.4). One step at a time, each with its own yes and test plan.

| # | Step | Done when |
|---|---|---|
| Q1 | **MQTT that a normal Home Assistant can use.** Username and password read from a file, like the API token. TLS that is really applied, with a CA file option and no "insecure" mode by default. On HAOS, the broker is found through the Supervisor (`services/mqtt`), with no typing. Discovery is sent again when HA restarts (`homeassistant/status` = `online`). An `origin` block in each config. | The publisher connects to a broker that needs a login, and to one that needs TLS, with the login and TLS refused when wrong; Supervisor discovery is tested with a fake Supervisor; HA restart is tested on the broker |
| Q2 | **One command to run it.** Installed commands (`modbus-bridge`), and the publisher can run inside the bridge process as an option, so a container or add-on runs one program. The separate publisher stays. | `pip install` gives the command; one process serves the API and publishes |
| Q3 | **Docker.** One image, a health check that does no device I/O, a data folder for the token and user quirks, and a compose example with Mosquitto. | The image starts on the emulator, its health check passes, and stops cleanly |
| Q4 | **Home Assistant add-on (optional install).** Ingress to the web page; options read from `/data/options.json` in Python (never through a shell file, see franklinwh-direct-connect-bridge #915); the broker from Q1; ready-made images for aarch64 and amd64. | The add-on installs and runs on a test HAOS against the emulator, and its entities appear |
| Q5 | **Several devices in one process.** Each device keeps its own lock (rule 7), poller and HA device. | Two emulators served by one bridge, each with correct data |
| Q6 | **Writes (P2W) and two-way HA entities.** Guards, from franklinwh-modbus-bridge (a fixed command list, clamping, read-back, an audit log, a revert timer) and our own (writes off by default): only a fixed list of commands; values clamped to the device's own SunSpec ratings; the device lock; an audit log of who asked; a read-back after each write; a revert timer where the device has one; risky actions (mode changes, off-grid) cannot be done by one HA tap. Optional FranklinWH extra: battery dispatch through the aGate 17000 registers, using the `franklinwh-modbus` register map and names only, as data with credit, written through this bridge's own async connection (no library, no second client; rule 7), marked as not documented by FranklinWH; tested on V12R02B60D00 and V12R02B65D00 at one site (franklinwh-modbus #157, #174). | Each write passes its own test plan against the emulator |

**Not copied from the sibling bridges:** a TLS setting that is stored but never applied; MQTT passwords stored where the API can return them; a global write switch that always allows writes; add-on options loaded through a shell file.

**Left for later:** a setup wizard, backups of settings, a "bridge alive" HA device that stays up when the device is down, cleanup of entities the bridge can prove it published, and HTTPS for the API.

### Queue C: charts and stored history (owner, 2026-12-05)

The owner: "default is real-time - baseline - next stored metrics based (local DB) - I would target the model the DC Bridge Analytics". Baseline: franklinwh-modbus-bridge's dashboard charts; target: franklinwh-direct-connect-bridge's Analytics tab. Generic (any SunSpec device) before FranklinWH-specific. One step at a time, each with its own yes and test plan.

| # | Step | Done when |
|---|---|---|
| C1 | **Power History, Live.** Modbus Bridge's card, samples kept in the page | Done 2026-12-05: `docs/test-plans/power-history-live.md` |
| C1a | **Baseline SunSpec rules (L1),** so the dashboard and chart work for a plain inverter: solar power and energy from M101–103 when M120 says PV | Done 2026-12-06: `docs/test-plans/baseline-sunspec-rules.md`. Grid and home for other makers still to come (a meter rule) |
| C2 | **Local store (SQLite).** Power samples and log lines kept on disk, with a retention limit | Samples survive a restart; old rows are pruned |
| C3 | **Power History ranges** (30m to 30d, Range…), **Energy Flow** (Day, Week, Month, Year) and **Events History**, from the store | Each matches Modbus Bridge's card against the emulator |
| C4 | **Analytics,** modelled on Direct Connect's Analytics tab | Its own plan, after a read of DC's code |

## 6. Decisions (owner, 2026-11-03)

- **D1.** The project is `modbus-bridge`, built on `modbus-connection`.
- **D2.** Units are published as the device reports them (W, Wh). Users can pick kW per entity in HA.
- **D3.** The neutral labels are N1–N11 as drafted. The names are reviewed when FranklinWH is built in P2.
- **D4.** The evaluator in 3a: a small fixed formula language, rules as data, and a trace on every result.
- **D5.** One HA device per unit id on the same address, all sharing one connection that takes turns. There is no HA device per SunSpec model.

### Added 2026-11-03

- **D6. Implemented points.** A point is either implemented by the device or not.
  1. A point that is not implemented is never published. It is listed in diagnostics only.
  2. An implemented point that gives no value is shown as unavailable, never as 0 or a guess (rule 8).
  3. With a PICS: a device's published SunSpec certification statement lists its implemented models and points. A PICS can be loaded as data to give a prebuilt profile for that maker, model and firmware, credited with its source.
  4. Without a PICS: the implemented points are discovered by reading the device several times. A point counts as not implemented only if it gives SunSpec's "not implemented" value on every read. A point that later gives a value becomes implemented, and this is logged.
  5. A PICS covers only what was certified. Readings outside it still come from raw register maps (goal 2).
- **D7. Two parts, with optional modules.**
  1. **Device model:** SunSpec models, PICS profiles, extensions, quirks and the evaluator (rule engine). It works out what a device offers and what each value means.
  2. **Bridge:** the Home Assistant bridge and UI, plus optional modules such as a scheduler, utility billing, notifications, a system viewer and dashboards. Each module can be switched on or off.
  3. **REST API is the mandatory glue.** The parts and modules connect through a REST API. It is always on and cannot be switched off.
- **D8. Home Assistant is fed through MQTT Discovery,** as in franklinwh-modbus-bridge. The HA publisher is a client of the REST API (D7). Known consequence for P4: in the handover's takeover test, the MQTT method kept history and automations but lost user names, icons and areas.
- **D9. Pushing changes.** A client asks the REST API for a full snapshot when it connects, then receives each change by server-sent events. Writes go the other way as ordinary REST requests.
- **D10. Writes come after P2,** in their own phase (P2W), once the quirk layers can set safe limits. Each write has its own written test plan.
- **D11. Import from franklinwh-modbus-bridge (optional, later).** An importer for franklinwh-modbus-bridge settings (schedules, billing and tariff templates) may be added for users moving across. No P5 function needs it to work (owner, 2026-11-16). If added, an import is checked and previewed before it is saved, and anything it cannot carry over is listed, never dropped silently.
- **D12. REST API and modules, learned from franklinwh-modbus-bridge** (review of commit fca3db3, 2026-11-03).
  1. Paths carry a version from the start: `/api/v1/...`.
  2. Clients that are programs (the MQTT publisher, modules) use API tokens. Browser sessions are for people only. **Note (owner, 2026-12-05):** for now the bridge has a Security switch named after Direct Connect's (its trusted-network list; simpler otherwise, #46), off by default here: off means no sign-in and only the trusted networks may connect; on means the API token, the page included. People's accounts and sign-in come later, if wanted.
  3. Switching a module off stops its background work, not only its pages.
  4. Ideas may be taken from franklinwh-modbus-bridge, and any reused code is credited (rule 10). FranklinWH-only parts, such as its wiring and its names, are not used (owner, 2026-11-16). The aGate 17000 registers may now be used, with franklinwh-modbus's register map and names only (as data, credited; the library itself is not used, as it is not async and would be a second client), marked as not documented by FranklinWH (owner, 2026-12-03; franklinwh-modbus #157; "experimental" dropped in #174).
  5. Importers ask the user again for passwords and tokens; they are never copied from an old database.
  6. Imported schedules need a table from FranklinWH action and condition names to the neutral labels (N7, N8). This is settled with the label review in P2.

## Credits

- FranklinWH register knowledge: [david2069/franklinwh-modbus](https://github.com/david2069/franklinwh-modbus) (MIT).
- Vendor quirks to be imported: [hilman2/ha-sunspec2](https://github.com/hilman2/ha-sunspec2) (MIT). Each imported file records the repo, path and commit, keeps the MIT copyright lines, and is listed in `THIRD_PARTY_NOTICES.md`.
