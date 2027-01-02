"""
A child project for the tests that lint with the shipped ESLint configs.

It holds the cfg/ files of the features it is given and borrows devenv's
node_modules, whose devDependencies include what every feature's config loads.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_COPY = _ROOT / "copy"
_NODE_MODULES = _ROOT / "node_modules"
_ESLINT = _NODE_MODULES / "eslint" / "bin" / "eslint.js"
_NODE = shutil.which("node") or ""
OFF = 0
WARNING = 1
ERROR = 2

needs_eslint = pytest.mark.skipif(
    not (_NODE and _ESLINT.is_file()), reason="needs node and bun install"
)


def make_project(tmp_path: Path, features: tuple[str, ...], config: str) -> Path:
    """Return a project with web, these features' configs and a frontend/src."""
    project = tmp_path / "project"
    (_COPY / "web").copy(project)
    for feature in features:
        for path in (_COPY / feature / "cfg").glob("eslint.config.*.js"):
            path.copy_into(project / "cfg")
    (project / "node_modules").symlink_to(_NODE_MODULES)
    (project / "package.json").write_text('{ "type": "module" }\n')
    (project / "eslint.config.js").write_text(config)
    (project / "frontend" / "src").mkdir(parents=True)
    return project


def _eslint(project: Path, *args: str) -> str:
    result = subprocess.run(  # noqa: S603
        [_NODE, str(_ESLINT), *args],
        check=False,
        capture_output=True,
        cwd=project,
        text=True,
    )
    assert not result.stderr
    return result.stdout


def lint(project: Path, path: str = ".") -> dict[str, set[str]]:
    """Lint path and return the rules reported in each file under frontend/."""
    return {
        Path(result["filePath"]).name: {m["ruleId"] for m in result["messages"]}
        for result in json.loads(_eslint(project, "--format", "json", path))
        if "frontend" in Path(result["filePath"]).parts
    }


def resolved(project: Path, probe: str) -> dict:
    """Return the config that ESLint resolves for probe."""
    return json.loads(_eslint(project, "--print-config", probe))


def severities(project: Path, probe: str) -> dict[str, int]:
    """Return the severity of every rule that ESLint resolves for probe."""
    rules = resolved(project, probe)["rules"]
    return {name: entry[0] for name, entry in rules.items()}
