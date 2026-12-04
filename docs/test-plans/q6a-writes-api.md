# Test plan: Q6a, writing through the API

Status: written on 2026-12-04, before the code; run the same day. All passed after two changes found in T4 (section 5).

## 1. Purpose

Queue step Q6, first part (design.md, "Queue Q1–Q6"; P2W): the bridge can write to a device through its REST API, with guards. Home Assistant controls (Q6b), confirmation of risky actions and revert timers (Q6c), and the aGate 17000 dispatch (Q6d) come later.

1. **Allow writes, per device, off by default.**
   - `--allow-writes` sets the start value for every device.
   - A setting saved from the web page (the device's new **Settings** tab, "Allow writes") takes precedence over `--allow-writes` (owner, 2026-12-04). It stays until it is changed there again.
   - The start log says, per device, whether writes are on or off and where that came from (`--allow-writes`, or the settings file with who changed it and when).
2. **`--settings DIR`** holds `settings.json` and one control log per device (`control-<id>.jsonl`).
   - Writes need it, because every write must be logged. `--allow-writes` without `--settings` is refused at start.
   - Without `--settings`, the web page shows the switch greyed out, with the reason.
3. **API:**
   - `GET /api/v1/devices/{id}/settings` gives `allow_writes`, where it came from, and the writable list.
   - `PUT /api/v1/devices/{id}/settings/allow_writes` with `{"value": true, "reason": "…"}` changes the setting and logs it.
   - `POST /api/v1/devices/{id}/command` with `{"slug": "704.WMaxLimPct", "value": 50}` writes. `?dry=1` checks without writing.
   - All need the API token.
4. **A fixed list, as data:** `write_sets/sunspec.json` lists the points that may be written, each with its source. It starts with `704.WMaxLimPct` and `704.WMaxLimPctEna`.
   - A point is written only if it is on the list, read-write in its SunSpec model, and implemented on the device.
   - Anything else is refused with 400, naming the slug.
5. **Values are checked, never changed (rule 8):**
   - A number outside the SunSpec model's range, or a value the scale cannot hold, is refused with 422 naming the limit.
   - An enum takes a name or a number from its options.
   - Unlike the siblings, nothing is clamped.
6. **The write itself:**
   - It holds the poll lock, so it waits for a poll and never overlaps one (rule 7).
   - It uses modbus-connection's own model write, which handles the scale factor.
   - The point is then read back. The reply is `{"ok", "confirmed", "detail", "before", "after"}`. `confirmed` is false if the device still reads another value.
   - A Modbus error from the device is answered with 502 and its message; nothing is guessed.
7. **Control log:** each write, refusal and switch change is a line with the time, who (`token N`), the action, the slug, the value before, the value asked for, the value after, the result and the reason. A write that cannot be logged is not made.
8. **Refused before writing:** writes off (403), device not ready or refused (503), bridge started without `--settings` (403).
9. `INSTALL.md` updated.

**Baseline (sibling bridges, checked on 2026-12-04 at franklinwh-direct-connect-bridge 69cc898 and franklinwh-modbus-bridge 00aaa08; user-visible behaviour only):**

| | Direct Connect | Modbus Bridge | modbus-bridge (Q6a) |
|---|---|---|---|
| Write switch | `allow_writes`, default off, but now always treated as on; the "Allow writes" UI switch was removed | none | `allow_writes` per device, off by default; `--allow-writes` at start, and the web page's "Allow writes" switch takes precedence |
| Command endpoint | `POST /api/battery/command` `{slug, value}`, `?dry=1` | `POST /api/gateways/{id}/command` `{slug, value}` | `POST /api/v1/devices/{id}/command` `{slug, value}`, `?dry=1` |
| Allow-list | fixed command tuple; unknown slug 422 | `COMMAND_SLUGS`; unknown slug 400 | a list kept as data; unknown slug 400 |
| Out of range | clamped to the rating, with a note in the reply | clamped | refused with 422 naming the limit (rule 8) |
| Read-back | `{ok, confirmed, detail}` | checked; fails on a mismatch | `{ok, confirmed, detail, before, after}` |
| Log | `control_log`: time, source, action, detail, result, ok | `control_log`, plus a Modbus write audit | `control-<id>.jsonl`: time, who, action, slug, before, asked, after, result, reason |
| Overlap with a poll | — | the write waits for the poll | the write waits for the poll (the poll lock) |

## 2. Setup

1. The project `.venv`.
2. Live: an emulator on 127.0.0.1:5124 (profile `agate-v12r02b65d00-candidate`, `--no-control`), and the bridge on 127.0.0.1:8121 with `--settings` in the scratchpad. The owner's 5120 and 8080 are left alone.

## 3. Steps and pass/fail

| # | Step | Pass | Fail |
|---|---|---|---|
| T1 | `.venv/bin/pytest`. New tests: (1) the precedence of the saved setting over `--allow-writes`, and the start log's source; (2) `--allow-writes` without `--settings` is refused; (3) each refusal in items 4, 5 and 8 has its code and message, and nothing is written; (4) a write goes to the right register, scaled, under the poll lock, and is read back; `confirmed` false when the device reads another value; (5) a Modbus error gives 502; (6) every write, refusal and switch change is logged; a write that cannot be logged is not made; (7) `?dry=1` writes nothing; (8) the Settings tab shows the switch, and greys it out without `--settings`. To check the tests can fail: skip the range check. | All pass; the break fails | Any fails, or the break passes |
| T2 | `ruff check .`, `ruff format --check .` | No problems | Any |
| T3 | Bridge with `--settings`, no `--allow-writes`; `POST …/command` `704.WMaxLimPct` = 50 | 403 "writes are off"; the register is unchanged (read with `/registers`); the refusal is logged | Written, or not logged |
| T4 | `PUT …/settings/allow_writes` true, then the same write | 200; `ok` and `confirmed` true; after the next poll, the point reads 50; one log line with before and after | Any not met |
| T5 | `704.WMaxLimPct` = 150; `704.WMaxLimPctEna` = "ENABLED"; slug `704.WSet`; `?dry=1` with 30 | 422 naming the limit, register unchanged; enum written and confirmed; 400 for the slug not listed; dry run 200 with nothing written | Any not met |
| T6 | Restart the bridge with `--allow-writes` after the switch was saved off on the page | Writes refused; the start log says "off (settings file, set by token 1 at …)" | Writes allowed |
| T7 | Open `/ui` in a browser, Settings tab | The switch shows the current state and its source; changing it changes the setting | Not shown, or no effect |
| T8 | Stop everything | Ports 5124 and 8121 free; the owner's 5120 and 8080 untouched | Any in use |

## 4. Not covered

1. Home Assistant controls (Q6b).
2. Confirmation of risky actions and revert timers (Q6c). Until then, nothing on the list is risky: the starting list is a power limit and its enable.
3. A real device; the emulator only.
4. Anyone with an API token can turn writes on. There are no separate roles; the log says which token did it.

## 5. Results

Run on 2026-12-04 on macOS, Python 3.12.15; emulator `franklinwh-gateway-emulator` (commit 79f737a) on 5124, profile `agate-v12r02b65d00-candidate`; bridge on 8121; headless Chrome for T7.

**Found in T4, and changed (owner's yes for item 2):**

1. **A device error after a write did not say what happened.** The first live write was applied (the register read 500 afterwards), but the bridge answered 502 "the device refused or did not answer". Now, after an error on the write itself, the point is read back and the answer says so: "the device gave an error for the write: …; it now reads 70.0 (it was 50.0)". An error before the write says "nothing was written". Tested in T1 and live.
2. **The aGate answers a write at 40000+ with the base-0 address** (40311 is answered as 311). The device applies the write, but a Modbus client must reject the reply. This is documented in franklinwh-modbus `docs/FRANKLINWH_SUNSPEC_QUIRKS.md`, "Firmware difference: the 40000 mirror", measured on V12R02B60D00; the emulator copies it. Quirk sets now have a `writes` kind. The FranklinWH set has `fwh-w-base0`: write at SunSpec base 0. It is:
   - logged at start, shown on the Quirks tab and in `/quirks`, and can be switched off with `--quirk-off`;
   - checked before each write: if the device does not answer SunSpec at base 0, the write is refused with 409 and nothing is written;
   - the value is still read back where it is polled.

**Seen, not changed:** on this emulator profile, as on the aGate it copies, a write of `704.WMaxLimPctEna` is accepted but not kept. The bridge answers `confirmed: false`, "written 1, but the device reads back 0". The setting is shown as it is, not as asked.

| # | Result | Output |
|---|---|---|
| T1 | Pass | `621 passed` (30 new in `tests/test_writes_q6a.py`; older tests given `settings=None, allow_writes=False`). Checked they can fail: with the range check skipped, 1 failed; put back. |
| T2 | Pass | `All checks passed!`, 107 files already formatted |
| T3 | Pass | 403 "writes are off for device 'unit1': off (default)"; register 40311 stayed 1000; one `refused` line in the control log. |
| T4 | Pass, after the changes above | Switch on: 200 and logged with the reason. `704.WMaxLimPct` = 50: `ok` and `confirmed` true, before 100.0, after 50.0, "written 50 and read back (written at base 0: fwh-w-base0)"; registers 40311 and 311 both 500; the point read 50.0 at the next poll; `write` and `result` lines in the log. |
| T5 | Pass | 150: 422 "above the maximum 100", register unchanged. 50.5: written and confirmed (the device's scale is 0.1). `704.WMaxLimPctEna` = "ENABLED": sent, `confirmed: false` (see above). `704.WSet`: 400 "not on the list of points to write". `?dry=1` with 30: 200, "would be written 30 (now 50.5); nothing was sent", register unchanged, no log line. |
| T6 | Pass | Switched off on the API, restarted with `--allow-writes`: the start log says "Writes for unit1: off (settings file, set by token 1 at …)"; a write is refused with 403. |
| T7 | Pass | Settings tab: the switch showed off, with its source; ticking it (with a reason typed) turned writes on, the text changed to "Now on (settings file, set by token 1 at …)", and the control log has the reason "T7 from the page". No error on the page. The enum's options are now shown (they were blank). |
| T8 | Pass | Ports 5124, 8121 and Chrome's 9333 free; no traceback in any log. The owner's 5120 and 8080 untouched. |

`INSTALL.md`: new section 8a, Writes; "What it does" and "does not do" updated.
