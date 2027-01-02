"""
devenv's type check reads every JavaScript file it ships or keeps in cfg/.

make lint runs the check itself; these tests keep a new file from escaping it.
"""

import json
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
# TypeScript 7, which a frontend compiles with. .bin/tsc is TypeScript 6.
_TSC = _ROOT / "node_modules" / "typescript-7" / "bin" / "tsc"
_FLOOR = _ROOT / "copy" / "web" / "cfg" / "browser-floor.js"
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


@pytest.mark.parametrize(
    "script", [path for path in _SCRIPTS if path.name != _FLOOR.name], ids=_name
)
def test_every_eslint_config_asks_editors_to_check_it(script: Path) -> None:
    """A project has no tsconfig.json, so the file itself turns the check on."""
    assert script.read_text().startswith("// @ts-check\n")


@pytest.mark.skipif(not _TSC.is_file(), reason="needs bun install")
def test_a_frontend_compiles_a_vite_config_that_reads_the_floor(tmp_path: Path) -> None:
    """
    Its tsc reads browser-floor.js too, and must find nothing wrong there.

    A Docker stage that builds the frontend has cfg/ and frontend/ but not the
    root's node_modules, so the types the file names are missing.
    """
    (tmp_path / "cfg").mkdir()
    _FLOOR.copy_into(tmp_path / "cfg")
    frontend = tmp_path / "frontend"
    frontend.mkdir()
    (frontend / "vite.config.ts").write_text(
        'import { BUILD_TARGET } from "../cfg/browser-floor.js";\n\n'
        "export const target: string[] = BUILD_TARGET;\n"
    )
    options = {
        "allowJs": True,
        "module": "esnext",
        "moduleResolution": "bundler",
        "noEmit": True,
        "strict": True,
        "types": [],
    }
    (frontend / "tsconfig.json").write_text(
        json.dumps({"compilerOptions": options, "include": ["vite.config.ts"]})
    )

    result = subprocess.run(  # noqa: S603
        [_TSC, "-p", "."], check=False, capture_output=True, cwd=frontend, text=True
    )

    assert result.returncode == 0, result.stdout
