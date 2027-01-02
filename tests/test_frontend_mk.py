"""copy/frontend/cfg/frontend.mk run by make, with a bun that only reports its call."""

import shutil
import subprocess
from pathlib import Path

import pytest

_COPY = Path(__file__).resolve().parent.parent / "copy"
_MAKE = shutil.which("make")
_BUN = '#!/bin/sh\necho "${PWD##*/}: $*"\n'

pytestmark = pytest.mark.skipif(not _MAKE, reason="needs make")


def _make(tmp_path: Path, target: str) -> list[str]:
    """
    Run target in a project with a frontend and return the calls to bun.

    The environment is bare: a BASH_ENV could put the real bun first on PATH.
    """
    project = tmp_path / "project"
    (project / "frontend").mkdir(parents=True)
    (_COPY / "frontend" / "cfg" / "frontend.mk").copy_into(project)
    (project / "Makefile").write_text("include frontend.mk\n")
    (project / "bin").mkdir()
    update = _COPY / "node" / "bin" / "update-deps-node.sh"
    update.copy_into(project / "bin", preserve_metadata=True)
    bun = tmp_path / "stubs" / "bun"
    bun.parent.mkdir()
    bun.write_text(_BUN)
    bun.chmod(0o755)

    assert _MAKE
    result = subprocess.run(  # noqa: S603
        [_MAKE, "-s", "--no-print-directory", target],
        cwd=project,
        check=True,
        capture_output=True,
        env={"PATH": f"{bun.parent}:/usr/bin:/bin"},
        text=True,
    )
    return result.stdout.splitlines()


@pytest.mark.parametrize(
    ("target", "calls"),
    [
        ("clean", ["project: run --cwd frontend --if-present clean"]),
        ("install", ["frontend: install"]),
        ("update", ["frontend: update", "frontend: outdated"]),
        ("test", ["project: run --cwd frontend test:ci"]),
        ("build", ["project: run --cwd frontend build"]),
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
        ("dev-frontend", ["project: run --cwd frontend dev"]),
    ],
)
def test_frontend_only_target(tmp_path: Path, target: str, calls: list[str]) -> None:
    """ESLint and Prettier run from the root, whose config and packages they use."""
    assert _make(tmp_path, target) == calls


@pytest.mark.parametrize("target", ["fix", "lint"])
def test_root_lint_runs_once(target: str) -> None:
    """node_root's own run covers frontend/, so frontend.mk adds no second one."""
    text = (_COPY / "frontend" / "cfg" / "frontend.mk").read_text()
    assert f"\n{target}:" not in text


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
