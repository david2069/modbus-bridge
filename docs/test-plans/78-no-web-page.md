# Test plan: #78, a guide to using the bridge without the web page

**Change.** A new page, `docs/guide/without-web-page.md` (in the site's Guide, and linked from INSTALL.md "Next steps" and the web page guide): setting the bridge up by options, environment variables and files, and doing each web-page action through the REST API with `curl`. Also, INSTALL.md and `docs/guide/home-assistant.md` no longer say the add-on "comes with release 0.2.0" as if it were still to come.

**Baseline.** Neither sibling has such a page; franklinwh-direct-connect-bridge's `docs/guide/quick-install.md` route A ("from the command line") is the nearest, and covers install only.

## Setup

The repo venv; franklinwh-gateway-emulator on 127.0.0.1:5502 (rule 6), nothing else polling it (rule 7; the HAOS VM off); a bridge from `main` on port 18080 with `--pics`, `--quirks`, `--settings` and `--user-quirks`, then one with none of `--settings` or `--user-quirks`.

## Steps and pass/fail

| # | Step | Pass |
|---|---|---|
| T1 | Every command on the page, in order, against the first bridge | Each answers as the page says |
| T2 | Allow writes, pause and a quirk switch-off against the second bridge | Each is refused, as the page says |
| T3 | `mkdocs build --strict` | Builds; the page is in the nav |

## Not covered

1. Security on (the token header is as in [The API](../guide/api.md), not run here).
2. `modbus-bridge mqtt` and `--mqtt` against a broker; `/mqtt` was checked with MQTT off only.
3. A real device.

## Results

2026-12-11, the bridge from `main` (b567446) on the emulator:

1. **T1 passed:**
   - `health`, `devices`, `registers?address=40000&count=4`, the `events` stream, `points`, `settings` and `ha-entities` answered.
   - Allow writes on, then a dry write of `704.WMaxLimPct` 50 ("nothing was sent"), the write (`confirmed: true`, 100 → 50) and Allow writes off.
   - Pause 30 min ("vendor tool"), the state, resume, restart.
   - `fwh-n1-r2` off and back on; `/mqtt` (`enabled: false`); `logs?limit=2`; the text and CSV exports written.
2. **T2 passed:** without `--settings`, Allow writes "cannot be changed" and pause is refused ("need the bridge started with --settings DIR"); without `--user-quirks`, switching a quirk off is refused ("user quirks are off"). The first draft said a quirk switch-off needed only the bridge and that `--allow-writes` applied without `--settings`; both were wrong and are corrected.
3. **T3 passed:** `mkdocs build --strict` built; the page is under Guide.
