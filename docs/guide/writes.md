# Writes

Part of the [install guide](../../INSTALL.md).

Writes are off for every device until you allow them. They need a folder for settings and the control log:

```sh
modbus-bridge run --device-host 192.0.2.10 \
  --quirks "$PKG/quirk_sets" --settings ~/.modbus-bridge-settings
```

1. **Allow writes:** on the web page, open the device's **Settings** tab and tick **Allow writes** (the page asks first); you can give a reason. Saved there, it takes precedence over `--allow-writes`, which only sets the start value for every device. The start log says, per device, whether writes are on and why.
2. **Write:** `POST /api/v1/devices/{id}/command` with `{"slug": "704.WMaxLimPct", "value": 50}`. Add `?dry=1` to check without writing. The answer says whether the device reads back the new value (`confirmed`).
3. **What is refused, with nothing written:** writes off (403); a point not on the list (400); a value outside its range, not a whole step of the device's scale, or an enum name it does not know (422). Values are never clamped or rounded.
4. **The control log** (`modbus-bridge.db` in the settings folder) has a row for every write, refusal, change of the switch and pause, resume or restart of the Modbus client: when (to the millisecond), which token, the value before, asked and after. For each write it also keeps what was actually sent, the register address and the raw register values, and the device's reply: `ok`, or the error with its Modbus exception code. That row is saved **before** the request is sent: if it cannot be saved, nothing is sent. Rows are kept for 90 days, at most 200,000, as FranklinWH Modbus Bridge keeps its write audit. A `control-<id>.jsonl` from an older version is copied in once and left as it is. Logs → Writes on the web page shows the rows, and its **Export CSV** and **Export JSON** buttons download them, with serials and IP addresses masked. The same as an API call: `GET /api/v1/devices/{id}/control-log/export?format=csv` (or `json`), with `since` and `until` in Unix seconds and `limit` for the newest rows, as FranklinWH Modbus Bridge's `/modbus-writes`.
5. **FranklinWH aGate:** writes are sent at SunSpec base 0 (quirk `fwh-w-base0`): the aGate answers a write at 40000+ with the wrong address. On the emulator, as on the aGate it copies, a write of `704.WMaxLimPctEna` is accepted but not kept, so the answer says `confirmed: false`.
