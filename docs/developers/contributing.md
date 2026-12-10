# Contributing

The rules for changing this repository are in [`CLAUDE.md`](https://github.com/david2069/modbus-bridge/blob/main/CLAUDE.md); issues follow the siblings' shared [issue policy](https://github.com/david2069/franklinwh-modbus-bridge/blob/main/docs/issue-policy.md). In short:

1. **One change, one branch, one pull request,** merged by the owner with a merge commit. The PR says `Refs #N`, the regression risk, and the counts from the checks below.
2. **A written test plan before the tests,** in `docs/test-plans/<step>.md`: setup, steps, pass and fail, what it does not cover. The results go back into it.
3. **Every code change has tests, and a mutation check:** break the change, run the tests, and name the tests that fail in the PR.
4. **Test against the emulator only** (`franklinwh-gateway-emulator`, its own port, stopped afterwards), never a real device; and only **one Modbus client per device**, the bridge included.
5. **No silent fallbacks:** a missing value is shown as missing, never as 0 or a guess.
6. **This repository is public:** no real IP addresses, serials, MAC addresses, names or email addresses. Use `192.0.2.x`, `<SERIAL>` and other placeholders.
7. **User-facing changes** go in `CHANGELOG.md` under `[Unreleased]`.

## Set up

```sh
python3.12 -m venv .venv && .venv/bin/pip install -e '.[dev]'
```

## The checks

```sh
.venv/bin/pytest -q
.venv/bin/ruff check . && .venv/bin/ruff format --check .
.venv/bin/pip install -r docs/requirements.txt && .venv/bin/mkdocs build --strict
```

After changing an endpoint, generate the [endpoint reference](api-endpoints.md) again; a test fails until you do:

```sh
.venv/bin/python tools/gen_api_reference.py
```

On every pull request, CI also installs the bridge the ways INSTALL.md describes (Docker Compose, the Docker image, pip; with and without a broker) and the Home Assistant add-on, and checks each against the emulator (`.github/workflows/install-smoke.yml`, `tools/install_smoke.py`).

## Where things are

| Path | What |
|---|---|
| `src/modbus_bridge/` | The bridge |
| `src/modbus_bridge/quirk_sets/`, `pics_profiles/`, `write_sets/` | Data: quirks, PICS profiles, the write list |
| `src/modbus_bridge/ui/index.html` | The web page |
| `addon/`, `repository.yaml` | The Home Assistant add-on |
| `tests/` | pytest |
| `docs/test-plans/` | A test plan per step, with its results |
| `tools/` | The install smoke check, the endpoint reference generator |
| `docs/design.md` | The agreed design (D1–D5) and phases |
