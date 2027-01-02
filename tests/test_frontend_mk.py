"""copy/frontend/cfg/frontend.mk run by make; bun and uv only report their calls."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_COPY = Path(__file__).resolve().parent.parent / "copy"
_MAKE = shutil.which("make")
_BUN_PATH = shutil.which("bun") or ""
_STUB = '#!/bin/sh\necho "${PWD##*/}: $*"\n'

pytestmark = pytest.mark.skipif(not _MAKE, reason="needs make")


def _make(tmp_path: Path, target: str) -> list[str]:
    """
    Run target in a project with a frontend and return the calls to bun and uv.

    The environment is bare: a BASH_ENV could put the real bun first on PATH.
    """
    project = tmp_path / "project"
    (project / "frontend").mkdir(parents=True)
    (_COPY / "frontend" / "cfg" / "frontend.mk").copy_into(project)
    (project / "Makefile").write_text("include frontend.mk\n")
    (project / "bin").mkdir()
    update = _COPY / "node" / "bin" / "update-deps-node.sh"
    update.copy_into(project / "bin", preserve_metadata=True)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for tool in ("bun", "uv"):
        (stubs / tool).write_text(_STUB)
        (stubs / tool).chmod(0o755)

    assert _MAKE
    result = subprocess.run(  # noqa: S603
        [_MAKE, "-s", "--no-print-directory", target],
        cwd=project,
        check=True,
        capture_output=True,
        env={"PATH": f"{stubs}:/usr/bin:/bin"},
        text=True,
    )
    return result.stdout.splitlines()


@pytest.mark.parametrize(
    ("target", "calls"),
    [
        ("clean", ["project: run --cwd frontend --if-present clean"]),
        ("install", ["frontend: install"]),
        (
            "update",
            [
                "frontend: update",
                "frontend: outdated",
                "frontend: run --no-project ../bin/check-npm-patches.py",
            ],
        ),
        ("test", ["project: run --cwd frontend test:ci"]),
        ("build", ["project: run --cwd frontend build"]),
        ("lint", ["project: run --cwd frontend --if-present typecheck"]),
    ],
)
def test_root_target_runs_the_frontends(
    tmp_path: Path, target: str, calls: list[str]
) -> None:
    """Each root target reaches frontend/ without a Makefile there."""
    assert _make(tmp_path, target) == calls


@pytest.mark.parametrize(
    ("target", "calls"),
    [
        (
            "fix-frontend",
            [
                "project: run eslint_d --cache --fix frontend",
                "project: run prettier --write frontend",
            ],
        ),
        (
            "lint-frontend",
            [
                "project: run eslint_d --cache frontend",
                "project: run prettier --check frontend",
            ],
        ),
        (
            "typecheck-frontend",
            ["project: run --cwd frontend --if-present typecheck"],
        ),
        ("dev-frontend", ["project: run --cwd frontend dev"]),
    ],
)
def test_frontend_only_target(tmp_path: Path, target: str, calls: list[str]) -> None:
    """ESLint and Prettier run from the root, whose config and packages they use."""
    assert _make(tmp_path, target) == calls


def test_root_fix_runs_once() -> None:
    """
    node_root's own run covers frontend/, so frontend.mk adds no second one.

    test_root_target_runs_the_frontends holds lint to the type check alone.
    """
    text = (_COPY / "frontend" / "cfg" / "frontend.mk").read_text()
    assert "\nfix:" not in text


@pytest.mark.skipif(not _BUN_PATH, reason="needs bun")
@pytest.mark.parametrize(
    ("scripts", "status", "output"),
    [
        ({}, 0, ""),
        ({"typecheck": "echo checked"}, 0, "checked"),
        ({"typecheck": "echo checked; exit 3"}, 2, "checked"),
    ],
    ids=["no-script", "passes", "fails"],
)
def test_lint_checks_types_where_the_frontend_can(
    tmp_path: Path, scripts: dict[str, str], status: int, output: str
) -> None:
    """The real bun skips a frontend without the script, and a failure fails lint."""
    (tmp_path / "frontend").mkdir()
    package = {"name": "demo-frontend", "scripts": scripts}
    (tmp_path / "frontend" / "package.json").write_text(json.dumps(package))
    (_COPY / "frontend" / "cfg" / "frontend.mk").copy_into(tmp_path)
    (tmp_path / "Makefile").write_text("include frontend.mk\n")

    assert _MAKE
    result = subprocess.run(  # noqa: S603
        [_MAKE, "-s", "--no-print-directory", "lint"],
        cwd=tmp_path,
        check=False,
        capture_output=True,
        env={"PATH": f"{Path(_BUN_PATH).parent}:/usr/bin:/bin"},
        text=True,
    )

    assert result.returncode == status
    assert result.stdout.strip() == output


def test_project_adds_a_step_before_the_frontend_tests(tmp_path: Path) -> None:
    """test-frontend stays double-colon: codex builds its choices first."""
    project = tmp_path / "project"
    project.mkdir()
    (project / "extra.mk").write_text("test-frontend:: ; @echo choices\n")
    (project / "GNUmakefile").write_text("include extra.mk\ninclude Makefile\n")

    assert _make(tmp_path, "test-frontend") == [
        "choices",
        "project: run --cwd frontend test:ci",
    ]
