"""copy/python: ty is the type checker lint runs, basedpyright is `make pyright`."""

import shutil
import subprocess
from pathlib import Path

import pytest

_PYTHON = Path(__file__).resolve().parent.parent / "copy" / "python"
_MAKE = shutil.which("make")


@pytest.mark.skipif(not _MAKE, reason="needs make")
@pytest.mark.parametrize(
    ("target", "runs", "never"),
    [
        ("typecheck", "ty check .", "basedpyright"),
        ("ty", "ty check .", "basedpyright"),
        ("pyright", "basedpyright .", "ty check"),
    ],
)
def test_type_check_targets(tmp_path: Path, target: str, runs: str, never: str) -> None:
    """Typecheck and ty run ty; only pyright runs basedpyright."""
    assert _MAKE
    (_PYTHON / "cfg" / "python.mk").copy_into(tmp_path)
    (tmp_path / "Makefile").write_text("include python.mk\n")

    result = subprocess.run(  # noqa: S603
        [_MAKE, "-n", "--no-print-directory", target],
        cwd=tmp_path,
        check=True,
        capture_output=True,
        text=True,
    )

    assert runs in result.stdout
    assert never not in result.stdout


def test_lint_type_checks_with_ty() -> None:
    """`make lint`, and so CI, type checks with ty and not basedpyright."""
    script = (_PYTHON / "bin" / "lint-python.sh").read_text()

    assert "ty check ." in script
    assert "basedpyright" not in script
