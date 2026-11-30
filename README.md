# modbus-bridge

A bridge for Modbus TCP energy devices: batteries, and solar and hybrid inverters.

- It reads **SunSpec** models and **raw register maps** through [modbus-connection](https://pypi.org/project/modbus-connection/).
- It applies each maker's, model's and firmware's **quirks as data**.
- It publishes the results for Home Assistant and other consumers.

**Status (2026-12-01):** early and read-only; tested against an emulator only. See [INSTALL.md](INSTALL.md) for how to install it and what it does and does not do today, and [docs/design.md](docs/design.md) for the design.

**Scope:** the simple, common site. That means one battery system, perhaps with AC or DC solar.

## Credits

- FranklinWH register knowledge: [david2069/franklinwh-modbus](https://github.com/david2069/franklinwh-modbus) (MIT).
- Vendor quirks will be imported from [hilman2/ha-sunspec2](https://github.com/hilman2/ha-sunspec2) (MIT), credited per file.

## Licence

MIT. See [LICENSE](LICENSE).
