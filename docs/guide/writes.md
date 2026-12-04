# Writes

Part of the [install guide](../../INSTALL.md).

Writes are off for every device until you allow them. They need a folder for settings and the control log:

```sh
modbus-bridge run --device-host 192.0.2.10 --token-file ~/.modbus-bridge-token \
  --quirks "$PKG/quirk_sets" --settings ~/.modbus-bridge-settings
```

1. **Allow writes:** on the web page, open the device's **Settings** tab and tick **Allow writes**; you can give a reason. Saved there, it takes precedence over `--allow-writes`, which only sets the start value for every device. The start log says, per device, whether writes are on and why.
2. **Write:** `POST /api/v1/devices/{id}/command` with `{"slug": "704.WMaxLimPct", "value": 50}`. Add `?dry=1` to check without writing. The answer says whether the device reads back the new value (`confirmed`).
3. **What is refused, with nothing written:** writes off (403); a point not on the list (400); a value outside its range, not a whole step of the device's scale, or an enum name it does not know (422). Values are never clamped or rounded.
4. **The control log** (`control-<id>.jsonl` in the settings folder) has a line for every write, refusal and change of the switch: when, which token, the value before, asked and after.
5. **FranklinWH aGate:** writes are sent at SunSpec base 0 (quirk `fwh-w-base0`): the aGate answers a write at 40000+ with the wrong address. On the emulator, as on the aGate it copies, a write of `704.WMaxLimPctEna` is accepted but not kept, so the answer says `confirmed: false`.
