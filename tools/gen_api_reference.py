#!/usr/bin/env python3
"""Write docs/developers/api-endpoints.md from the bridge's own OpenAPI schema (step 5).

After franklinwh-direct-connect-bridge c78271b ``tools/gen_api_reference.py`` (MIT): the
reference is generated, never written by hand, so it cannot drift from the code.
``tests/test_api_reference.py`` fails when the file is out of date.

    .venv/bin/python tools/gen_api_reference.py          # write the file
    .venv/bin/python tools/gen_api_reference.py --check  # exit 1 if it is out of date
"""

from __future__ import annotations

import sys
from pathlib import Path

from modbus_bridge.api import create_app

OUT = Path(__file__).resolve().parents[1] / "docs" / "developers" / "api-endpoints.md"
METHODS = ("get", "post", "put", "delete")

HEAD = """# REST endpoint reference

Generated from the bridge's OpenAPI schema by `tools/gen_api_reference.py`; do not edit by
hand. Every path starts with `/api/v1`. With Security on, every one but `/api/v1/health`
needs `Authorization: Bearer <token>` ([REST API](rest-api.md)). While the bridge runs, the
same schema is at `/openapi.json` and as a page at `/docs`.

| Method | Path | What it does | Query parameters |
|---|---|---|---|
"""


def _cell(text: str) -> str:
    return " ".join(text.split()).replace("``", "`").replace("|", "\\|")


def render() -> str:
    schema = create_app({}, ["token"]).openapi()
    rows = []
    for path, item in sorted(schema["paths"].items()):
        for method in METHODS:
            op = item.get(method)
            if op is None:
                continue
            doc = (op.get("description") or "").strip().split("\n\n")[0]
            query = [p["name"] for p in op.get("parameters", []) if p.get("in") == "query"]
            rows.append(
                f"| {method.upper()} | `{path}` | {_cell(doc) or '—'} | "
                f"{', '.join(f'`{q}`' for q in query) or '—'} |"
            )
    return HEAD + "\n".join(rows) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        current = OUT.read_text(encoding="utf-8") if OUT.exists() else ""
        if current != text:
            print(f"{OUT} is out of date: run tools/gen_api_reference.py", file=sys.stderr)
            return 1
        return 0
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(text, encoding="utf-8")
    print(f"Wrote {OUT} ({text.count(chr(10)) - HEAD.count(chr(10))} endpoints)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
