import tomllib
from pathlib import Path

import modbus_bridge


def test_package_imports_and_has_version() -> None:
    # The installed version is the one pyproject.toml declares (both change at a release).
    pyproject = Path(__file__).parent.parent / "pyproject.toml"
    assert modbus_bridge.__version__ == tomllib.loads(pyproject.read_text())["project"]["version"]
