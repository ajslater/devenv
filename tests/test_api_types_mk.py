"""copy/api_types/cfg/api_types.mk run by make beside frontend.mk."""

import shutil
import subprocess
from pathlib import Path

import pytest
from _makefiles import include_features

_COPY = Path(__file__).resolve().parent.parent / "copy"
_MAKE = shutil.which("make")
_STUB = '#!/bin/sh\necho "${0##*/} $*"\n'
_CHECK = "uv run bin/build-api-types.py --check"

pytestmark = pytest.mark.skipif(not _MAKE, reason="needs make")


def _make(project: Path, target: str, *flags: str) -> list[str]:
    """
    Run target with the includes add_features.py writes; return the tool calls.

    django.mk also names build-frontend, so it is there too.
    """
    features = ("api_types", "django", "frontend")
    (project / "cfg").mkdir()
    for feature in features:
        (_COPY / feature / "cfg" / f"{feature}.mk").copy_into(project / "cfg")
    (project / "Makefile").write_text(include_features("", features))
    (project / "frontend").mkdir()
    (project / "bin").mkdir()
    for name in ("bin/lint-django.sh", "stubs/bun", "stubs/uv"):
        stub = project / name
        stub.parent.mkdir(exist_ok=True)
        stub.write_text(_STUB)
        stub.chmod(0o755)

    assert _MAKE
    result = subprocess.run(  # noqa: S603
        [_MAKE, "-s", "--no-print-directory", *flags, target],
        cwd=project,
        check=True,
        capture_output=True,
        env={"PATH": f"{project / 'stubs'}:/usr/bin:/bin"},
        text=True,
    )
    assert not result.stderr
    return result.stdout.splitlines()


@pytest.mark.parametrize("flags", [(), ("-j4",)], ids=["serial", "parallel"])
@pytest.mark.parametrize(
    ("target", "call"),
    [
        ("typecheck-frontend", "bun run --cwd frontend --if-present typecheck"),
        ("test-frontend", "bun run --cwd frontend test:ci"),
        ("build-frontend", "bun run --cwd frontend build"),
    ],
)
def test_types_are_current_before_the_frontend_reads_them(
    tmp_path: Path, target: str, call: str, flags: tuple[str, ...]
) -> None:
    """test-frontend is a :: target, whose rules run in include order."""
    assert _make(tmp_path, target, *flags) == [_CHECK, call]


def test_lint_checks_the_types_once(tmp_path: Path) -> None:
    """Lint needs them itself and for the frontend's type check."""
    calls = _make(tmp_path, "lint")

    assert calls.count(_CHECK) == 1
    assert calls.index(_CHECK) < calls.index(
        "bun run --cwd frontend --if-present typecheck"
    )


def test_build_api_types_writes_them(tmp_path: Path) -> None:
    """No --check, so committed types are written too."""
    assert _make(tmp_path, "build-api-types") == ["uv run bin/build-api-types.py"]
