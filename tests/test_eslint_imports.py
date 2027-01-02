"""
Every package the shipped ESLint configs import is one their feature declares.

One that is only a dependency of another package resolves while the installer
happens to put it at the top of node_modules, and not otherwise.
"""

import json
import re
from pathlib import Path

import pytest

from scripts._devenv_common import FEATURES

_ROOT = Path(__file__).resolve().parent.parent
_CONFIGS = sorted((_ROOT / "copy").glob("*/cfg/*.js"))
_IMPORT_RE = re.compile(r'^(?:import|\}) .*?"(?P<name>[^"]+)";$', re.MULTILINE)


def _with_requirements(feature: str) -> set[str]:
    """Return the feature and everything it requires, directly or not."""
    return {feature}.union(*map(_with_requirements, FEATURES[feature].requires))


def _declared(feature: str) -> set[str]:
    """Return the root packages that a project with the feature is given."""
    return {
        package
        for name in _with_requirements(feature)
        if (template := _ROOT / "merge" / name / "package.json").is_file()
        for package in json.loads(template.read_text()).get("devDependencies", {})
    }


def _imported(config: Path) -> set[str]:
    """Return the packages a config imports, without the path inside them."""
    names = {match["name"] for match in _IMPORT_RE.finditer(config.read_text())}
    return {
        "/".join(name.split("/")[: 2 if name.startswith("@") else 1])
        for name in names
        if not name.startswith((".", "node:"))
    }


@pytest.mark.parametrize(
    "config", _CONFIGS, ids=lambda path: f"{path.parts[-3]}/{path.name}"
)
def test_configs_import_only_declared_packages(config: Path) -> None:
    """An undeclared import breaks lint in a project that installs differently."""
    assert _imported(config) <= _declared(config.parts[-3])


def test_imports_are_found() -> None:
    """The pattern reads default, named and multi-line imports."""
    config = _ROOT / "copy" / "node_root" / "cfg" / "eslint.config.base.js"

    assert {"globals", "eslint", "@eslint/js"} <= _imported(config)
