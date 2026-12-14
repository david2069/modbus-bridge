# Test plan: the Grid pill and Grid Status tile read 701 ConnSt (#108)

Owner's choice on 2026-12-14: "ConnSt only" (SunSpec 701 ConnSt; DERMode stays hidden on the aGate).

## Baseline

| | FranklinWH Modbus Bridge (38ce033) | Here before | Here after |
|---|---|---|---|
| Grid pill, device bar | "Grid: Grid Following" from 701.DERMode (franklinwh-modbus `grid_mode`) | from 701.DERMode only; never shown on an aGate (DERMode hidden, `fwh-q-dermode`) | from 701.ConnSt: Connected (green) or Disconnected (red); DERMode only on a device without ConnSt |
| Live Points, Grid Status tile | from 701.DERMode | the same; never shown on an aGate | as the pill |

DERMode stays hidden on the aGate: its SunSpec profile lists it as not implemented, and it read "PV clipped" at night 12 times out of 13.

## Setup

1. `tests/test_ui_grid.py`: the made-up device from `tests/test_api.py` in this process, answered through Playwright routes, with 701.ConnSt and/or 701.DERMode added to its `/points` answer (it has no model 701). Playwright and Google Chrome; no network, no device.
2. Looked at by eye against the emulator, which implements 701.ConnSt and has DERMode hidden by the FranklinWH quirk set.

## Steps and pass/fail

1. ConnSt = CONNECTED and no DERMode (as the aGate): the pill reads Connected, green, and its source names 701.ConnSt; the tile reads Connected.
2. ConnSt = DISCONNECTED and DERMode = Grid Following: ConnSt wins; Disconnected, red; the tile reads Disconnected.
3. DERMode = Grid Forming and no ConnSt: the pill reads Grid Forming, amber, source 701.DERMode (nothing lost for other devices).
4. Mutation check: break each part and see a test fail.

## Not covered

1. Whether ConnSt changes when the aGate goes off grid: not measured here (no real device, rule 6). The emulator's value is fixed.
2. Real phones and Safari.

## Results

1. `tests/test_ui_grid.py`: 3 passed.
2. Mutation check, each alone, the page restored after:

   | Broken | Failed |
   |---|---|
   | the pill from DERMode only (as before) | ConnSt shown; ConnSt wins |
   | the tile from DERMode only (as before) | ConnSt shown; ConnSt wins |
   | the pill from ConnSt only (DERMode lost for other devices) | DERMode still shows |
   | Disconnected not red | ConnSt wins |

3. Full suite 843 passed; ruff clean; mkdocs `--strict` built.
4. G1s on 8a3e6a4 against the emulator (2026-12-14): **50/50**.
5. Looked at by eye against the emulator (an aGate X, DERMode hidden): at 1440 px and 390 px the device bar shows "Grid Connected" (green) before "Inverter Running", and Live Points shows "Grid Status: Connected". Before this change both were missing.
6. G1 (the VM) not run: the page only; it runs in the next release's gate.
