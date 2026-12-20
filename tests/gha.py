"""Paths and loaders for the tests of devenv's GitHub Actions."""

from pathlib import Path
from typing import Any

import yaml

_TESTS = Path(__file__).resolve().parent
ROOT = _TESTS.parent
CI = ROOT / "copy" / "ci"
WORKFLOWS = CI / ".github" / "workflows"
ACTIONS = CI / ".github" / "actions"
# The one caller: every ci project runs this ci.yml.
STD_CALLER = ROOT / "copy" / "gha_std" / ".github" / "workflows" / "ci.yml"


def load(path: Path) -> dict[Any, Any]:
    """Parse a workflow or action."""
    return yaml.safe_load(path.read_text())


def trigger(workflow: dict[Any, Any]) -> Any:
    """Return a workflow's on: value."""
    # PyYAML reads the bare key `on` as the boolean True.
    return workflow[True]
