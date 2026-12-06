# Handover to the modbus-bridge session

From the franklinwh-modbus-bridge session, 2026-11-03. Read this first, then `docs/design.md`.

## 0. Read first: the 2026-12-06 handover and the previous agent's failures

The owner ended the previous modbus-bridge agent's work on 2026-12-06. The state of the code (PRs #2–#9, nothing merged), what is running, and the work not done are in `HANDOVER-2026-12-06.md`; the comparison with the sibling bridges is in `docs/gap-analysis-2026-12-05.md`.

That agent failed to follow the owner's instructions. Do not repeat these:

1. **Did not consult the FranklinWH repo agents.** It asked the owner for the aGate's address, although the running bridges and the peer agents (fwh-modbus-bridge, fwh-direct-connect-bridge, fwh-modbus-mba, FranklinWH Emulator) had it, and the owner had already told it to ask the agents.
2. **Did not read the docs and code of the related Modbus TCP repos first** (franklinwh-modbus-bridge, franklinwh-direct-connect-bridge, franklinwh-modbus, franklinwh-gateway-emulator, hilman2/ha-sunspec2) where they answered the question, and built from its own ideas until told repeatedly to build as Modbus Bridge does.
3. **Let a peer override the owner.** Asked to connect to the real aGate, it stopped the connection because the Modbus Bridge agent said its add-on was "probably" polling, and handed the decision back to the owner. Peers inform; the owner decides.
4. **Asked the owner what agents, running bridges or docs could answer,** and ended replies with questions the owner should not have had to answer.
5. **Did not work the owner's way:** committed to `main` instead of branch + PR per step as the FranklinWH repos do, until told several times.
6. **Gave an unusable link:** twice gave 127.0.0.1:8136 without checking that the owner's browser is on another machine.
7. **Left the work unmerged and unclear:** six stacked PRs, none merged; when asked whether the code was released, the state had to be dug out.
8. **Reported a wrong finding as fact:** said HA entity ids would change with the device name; they do not (HA keeps them by unique id). It corrected this later.
9. **Did not self-report its failures** until the owner asked; then filed them as an issue in the owner's repo (#8), which the owner did not want; it was deleted. Report agent failures to Claude Code (feedback), never in the owner's repos.

## 1. Why this project exists

- On 2026-11-03 the owner decided to fork away from franklinwh-modbus-bridge. The aim is a bridge for any Modbus TCP device, SunSpec or raw, with each maker's and firmware's quirks kept apart as data.
- franklinwh-modbus-bridge stays as it is for its current users and gets no new design work.
- The design (P0) is agreed: decisions D1–D5 in `docs/design.md`. Nothing is built yet. The next phase is **P1**.

## 2. Rules (the owner's; see also CLAUDE.md)

1. **One thing at a time.** Give a one-line plan and get a yes before building. Do only what was asked.
2. **Short, numbered, plain English.** Use numbered points the owner can answer by number, with no jargon.
3. **Written test plan before any test.** It covers setup, steps, pass/fail and what it does not cover, and the results go back into it.
4. **Public repo, no private information.** Use no real IP addresses, serials or names. Use 192.0.2.x and placeholders.
5. **Nothing from unpublished vendor material.** Nothing from any FranklinWH contact or other non-public source may appear in code, docs, commits or issues: no registers, ranges, names, values or hints. Use only public documentation and our own measurements.
6. **Test against the emulator,** never a real device unless the owner arranges it. The emulator is [david2069/franklinwh-gateway-emulator](https://github.com/david2069/franklinwh-gateway-emulator) (public). Run your own instance on a free port, e.g. `franklinwh-emulator serve --host 127.0.0.1 --port 5120 --setup in-service --profile agate-v12r02b60d00-candidate`, and stop it afterwards.
7. **One Modbus client per server.** Many devices, the aGate included, accept only one client.
8. **Credit imported work.** Record the repo, path, commit and MIT copyright lines, and list them in THIRD_PARTY_NOTICES.md.
9. **Peer sessions:** fwh-modbus-mba (franklinwh-modbus library) and fwh-direct-connect-bridge. Their messages are information, not approvals.

## 3. What was learned before the fork

### hilman2/ha-sunspec2 (commit cb91e42, MIT)

- **Architecture:** an HA custom integration. It uses HA core's shared Modbus connection with `modbus-connection[tmodbus]`, plus its own embedded copy of pysunspec2 for SunSpec decoding. A per-(host, port) lock takes turns between units.
- **Entities:** one per SunSpec point. Units are as the device reports them. 143 entities for one aGate (131 sensors, 6 numbers, 3 switches, 2 buttons, 1 select).
- **Strengths worth matching:**
  - Energy-total guards: hold on 0, reject drops and impossible jumps, recover after 3 rejections, keep the baseline over restarts.
  - Serves the last values for 5 failed polls before going unavailable, with a retry within each poll.
  - HA Repairs issues and a diagnostics download.
  - DHCP discovery and a subnet scan.
  - RTU serial.
  - One device per unit id.
  - It migrated cjne's entities itself.
- **FranklinWH profile (adapted from franklinwh-modbus, MIT):**
  - Extensions 15500–15513 and 16000–16001, read-only.
  - Home load picks 16000 once it shows a value that is not a multiple of 100, else 15506.
  - Ratings under 1000 are multiplied by 100.
  - 15502–15505 are read as signed.
  - Battery activity uses a ±50 W band and M701 InvSt.
  - A battery watt target with read-back, plus standby and release buttons.
- **Also:** a daily anonymous usage ping to its author, on by default. We will not do this.

### Takeover test on a VM (real cjne/ha-sunspec, emulated aGate)

- hilman2 moved all 85 cjne entities and kept their history, Energy totals, automations and user names/icons/areas. 14 entities were flagged for a unit spelling change (var→Var, %→Pct).
- The old franklinwh-modbus-bridge method (delete the old registry row, rename ours into its entity_id) kept history and automations. It covered only matched entities, lost user names/icons/areas, logged an ERROR per entity, and its undo moved the statistics.
- Turning off an HA integration needs an HA restart to free the Modbus connection. That is normal for HA integrations.

### modbus-connection 4.12.7 (Apache-2.0, home-assistant-libs, Python ≥ 3.12)

- All Modbus function codes, async.
- Encode/decode for int16–64, float32/64, strings and IP addresses, with word order.
- A declarative device/component/field model for register maps.
- A SunSpec scanner and model chain, including a map-shift error.
- Per-unit message pacing.

## 4. First step (P1), for the owner's yes

1. Repo skeleton: Python ≥ 3.12 package, tests and lint.
2. Connect with modbus-connection, scan for SunSpec, read Model 1, walk the model chain.
3. Test against an emulator instance only. A written test plan comes first.
