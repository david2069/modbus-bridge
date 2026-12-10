"""docs/developers/api-endpoints.md is generated from the OpenAPI schema (step 5, part 3);
this fails when an endpoint changes and the file is not generated again."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_api_reference_is_current() -> None:
    tool = ROOT / "tools" / "gen_api_reference.py"
    done = subprocess.run([sys.executable, str(tool), "--check"], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr


def test_every_endpoint_says_what_it_does() -> None:
    from modbus_bridge.api import create_app

    app = create_app({}, ["t"])
    bare = [r.path for r in app.routes if r.path.startswith("/api") and not r.endpoint.__doc__]
    assert bare == []
