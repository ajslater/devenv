"""
devenv's type check reads every JavaScript file it ships or keeps in cfg/.

make lint runs the check itself; these tests keep a new file from escaping it.
"""

import json
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_TSC = _ROOT / "node_modules" / ".bin" / "tsc"
_SCRIPTS = [
    _ROOT / "eslint.config.js",
    *sorted(
        path for top in ("cfg", "copy", "init") for path in (_ROOT / top).rglob("*.js")
    ),
]


def _name(path: Path) -> str:
    return str(path.relative_to(_ROOT))


@pytest.mark.skipif(not _TSC.is_file(), reason="needs bun install")
def test_every_script_is_type_checked() -> None:
    """tsconfig.json includes each file, in strict mode."""
    result = subprocess.run(  # noqa: S603
        [_TSC, "--showConfig"], check=True, capture_output=True, cwd=_ROOT, text=True
    )
    config = json.loads(result.stdout)
    included = {(_ROOT / name).resolve() for name in config["files"]}

    assert set(_SCRIPTS) <= included
    assert config["compilerOptions"]["checkJs"]
    assert config["compilerOptions"]["strict"]


@pytest.mark.parametrize("script", _SCRIPTS, ids=_name)
def test_every_script_asks_editors_to_check_it(script: Path) -> None:
    """A project has no tsconfig.json, so the file itself turns the check on."""
    assert script.read_text().startswith("// @ts-check\n")
