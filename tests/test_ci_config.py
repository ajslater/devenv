"""
copy/ci/bin/ci_config.py: a project's [tool.devenv.ci], read for the CI gate.

Without the table a project gets what devenv-check's inputs used to default
to. Each rejection exits 2 with one line, so make lint names the mistake.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tomllib
from typing import Any
lazy from pathlib import Path

import pytest

from tests.gha import CI, WORKFLOWS, load

_SCRIPT = CI / "bin" / "ci_config.py"
_SPEC = importlib.util.spec_from_file_location("ci_config", _SCRIPT)
assert _SPEC
assert _SPEC.loader
ci_config = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ci_config
_SPEC.loader.exec_module(ci_config)

CIConfigError = ci_config.CIConfigError
_EXIT_CONTENT_ERROR = 2
# The runner sets these; ci_config.py annotates its errors when GITHUB_ACTIONS is.
_RUNNER_KEYS = frozenset(("CI", "GITHUB_ACTIONS"))

# devenv-check.yml's input defaults before 0.7.0 moved them here.
_OLD_MATRIX = [
    {"name": "Lint", "make": "lint", "junit": False, "dist": False},
    {"name": "Test", "make": "test", "junit": True, "dist": False},
    {"name": "Build Dist", "make": "build", "junit": False, "dist": True},
]

_CODEX = """\
[tool.devenv]
django-settings-module = "codex.settings"

[tool.devenv.ci]
target = "codex-ci"
docker-release = true

[[tool.devenv.ci.check]]
name = "Lint"
make = "lint"

[[tool.devenv.ci.check]]
name = "Test Frontend"
make = "test-frontend"

[[tool.devenv.ci.check]]
name = "Test Python"
make = "django-check test-python"
junit = true

[[tool.devenv.ci.check]]
name = "Build Dist"
make = "build-choices build-frontend collectstatic build-only"
dist = true
"""

_NATIVE = """\
[tool.devenv.ci]
container = false
runner = "macos-latest"
"""


def _read(text: str) -> dict[str, str]:
    return ci_config.read_config(tomllib.loads(text))


def _matrix(outputs: dict[str, str]) -> list[dict[str, Any]]:
    return json.loads(outputs["matrix"])


def test_without_a_table_the_old_defaults() -> None:
    """A project without [tool.devenv.ci] runs as it did before 0.7.0."""
    for text in ("", '[project]\nname = "demo"\n', "[tool.devenv]\n"):
        outputs = _read(text)
        assert outputs == {
            "ci-target": "",
            "container": "true",
            "runner": "ubuntu-latest",
            "docker": "false",
            "matrix": outputs["matrix"],
        }
        assert _matrix(outputs) == _OLD_MATRIX


def test_codex_shaped_table() -> None:
    """A CI stage, four combos and the Docker release; other devenv keys stay."""
    outputs = _read(_CODEX)
    assert outputs["ci-target"] == "codex-ci"
    assert outputs["container"] == "true"
    assert outputs["docker"] == "true"
    assert [(combo["name"], combo["make"]) for combo in _matrix(outputs)] == [
        ("Lint", "lint"),
        ("Test Frontend", "test-frontend"),
        ("Test Python", "django-check test-python"),
        ("Build Dist", "build-choices build-frontend collectstatic build-only"),
    ]
    flags = [(combo["junit"], combo["dist"]) for combo in _matrix(outputs)]
    assert flags == [(False, False), (False, False), (True, False), (False, True)]


def test_native_shaped_table() -> None:
    """wpls: no container, a macOS runner and the default combos."""
    outputs = _read(_NATIVE)
    assert outputs["container"] == "false"
    assert outputs["runner"] == "macos-latest"
    assert outputs["docker"] == "false"
    assert _matrix(outputs) == _OLD_MATRIX


def test_matrix_is_one_line() -> None:
    """A GITHUB_OUTPUT line ends at its newline."""
    assert "\n" not in _read(_CODEX)["matrix"]


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("[tool.devenv.ci]\ntarge = 'x'\n", "has an unknown key: targe"),
        ("[tool.devenv]\nci = 1\n", "tool.devenv.ci must be a table"),
        ("[tool]\ndevenv = 'x'\n", "tool.devenv must be a table"),
        ("[tool.devenv.ci]\ntarget = 1\n", "target must be a string"),
        ("[tool.devenv.ci]\ncontainer = 'false'\n", "container must be true or false"),
        ("[tool.devenv.ci]\ncontainer = 0\n", "container must be true or false"),
        ("[tool.devenv.ci]\nrunner = ''\n", "runner must not be empty"),
        ('[tool.devenv.ci]\nrunner = """a\nb"""\n', "runner must be one line"),
        ("[tool.devenv.ci]\ndocker-release = 'yes'\n", "must be true or false"),
        ("[tool.devenv.ci]\ncheck = 'lint'\n", "must be an array of tables"),
        ("[tool.devenv.ci]\ncheck = ['lint']\n", "number 1 must be a table"),
        (
            "[[tool.devenv.ci.check]]\nname = 'Lint'\n",
            "number 1 needs make",
        ),
        (
            (
                "[[tool.devenv.ci.check]]\nname = 'B'\nmake = 'b'\ndist = true\n"
                "[[tool.devenv.ci.check]]\nname = 'L'\nmake = ''\n"
            ),
            "number 2: make must not be empty",
        ),
        (
            "[[tool.devenv.ci.check]]\nname = 'B'\nmake = 'b'\ndist = 1\n",
            "dist must be true or false",
        ),
        (
            "[[tool.devenv.ci.check]]\nname = 'B'\nmake = 'b'\ndist = true\nja = true\n",
            "has an unknown key: ja",
        ),
    ],
)
def test_rejects_a_malformed_table(text: str, reason: str) -> None:
    """An unknown key, a wrong type or an empty string is an error."""
    with pytest.raises(CIConfigError, match=reason):
        _read(text)


_LINT = "[[tool.devenv.ci.check]]\nname = 'Lint'\nmake = 'lint'\n"
_BUILD = "[[tool.devenv.ci.check]]\nname = 'Build'\nmake = 'build'\ndist = true\n"


@pytest.mark.parametrize(
    ("text", "count"),
    [("[tool.devenv.ci]\ncheck = []\n", 0), (_LINT, 0), (_BUILD + _BUILD, 2)],
)
def test_exactly_one_combo_uploads_the_dist(text: str, count: int) -> None:
    """The deploy jobs download one python-dist, so one combo must build it."""
    with pytest.raises(CIConfigError, match=f"must have dist = true, not {count}$"):
        _read(text)


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        (
            "[tool.devenv.ci]\ndocker-release = true\n",
            "docker-release needs a target",
        ),
        (
            "[tool.devenv.ci]\ndocker-release = true\ntarget = 'ci'\ncontainer = false\n",
            "docker-release needs container = true",
        ),
    ],
)
def test_docker_release_needs_a_ci_stage_and_the_container(
    text: str, reason: str
) -> None:
    """Without a target the release image would be the CI image."""
    with pytest.raises(CIConfigError, match=reason):
        _read(text)


def _script(
    cwd: Path, *args: str, github_actions: str = ""
) -> subprocess.CompletedProcess[str]:
    """Run the script without the runner's CI variables, or GITHUB_ACTIONS as given."""
    env = {key: value for key, value in os.environ.items() if key not in _RUNNER_KEYS}
    if github_actions:
        env["GITHUB_ACTIONS"] = github_actions
    return subprocess.run(  # noqa: S603
        [sys.executable, str(_SCRIPT), *args],
        cwd=cwd,
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )


def _run(
    tmp_path: Path, text: str, *args: str, github_actions: str = ""
) -> subprocess.CompletedProcess[str]:
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(text)
    return _script(
        tmp_path, "--pyproject", str(pyproject), *args, github_actions=github_actions
    )


def test_cli_writes_the_gate_outputs(tmp_path: Path) -> None:
    """The same key=value lines go to stdout and the GITHUB_OUTPUT file."""
    github_output = tmp_path / "github_output"
    github_output.write_text("tree=abc\n")

    result = _run(tmp_path, _CODEX, "--github-output", str(github_output))

    assert result.returncode == 0, result.stderr
    lines = result.stdout.splitlines()
    assert [line.partition("=")[0] for line in lines] == [
        "ci-target",
        "container",
        "runner",
        "docker",
        "matrix",
    ]
    assert github_output.read_text() == "tree=abc\n" + result.stdout


def test_cli_check_prints_nothing(tmp_path: Path) -> None:
    """lint-ci.sh only wants the exit status."""
    result = _run(tmp_path, _CODEX, "--check")

    assert result.returncode == 0, result.stderr
    assert result.stdout == ""


@pytest.mark.parametrize("check", [(), ("--check",)])
@pytest.mark.parametrize(
    ("github_actions", "prefix"), [("", "ERROR: "), ("true", "::error::")]
)
def test_cli_error_is_one_line(
    tmp_path: Path, check: tuple[str, ...], github_actions: str, prefix: str
) -> None:
    """An invalid table exits 2 with one line naming the file and the key."""
    result = _run(
        tmp_path,
        "[tool.devenv.ci]\nrunr = 'x'\n",
        *check,
        github_actions=github_actions,
    )

    assert result.returncode == _EXIT_CONTENT_ERROR
    assert result.stdout == ""
    (line,) = result.stderr.splitlines()
    assert line.startswith(prefix)
    assert line.endswith("pyproject.toml: tool.devenv.ci has an unknown key: runr")


def test_cli_bad_toml_and_missing_file(tmp_path: Path) -> None:
    """Unparsable or absent pyproject.toml exits 2 too."""
    assert _run(tmp_path, "[tool\n").returncode == _EXIT_CONTENT_ERROR
    missing = _script(tmp_path, "--pyproject", str(tmp_path / "nope.toml"))
    assert missing.returncode == _EXIT_CONTENT_ERROR


def test_gate_outputs_are_the_script_outputs() -> None:
    """The gate passes on every key the script prints, from the info step."""
    gate = load(WORKFLOWS / "devenv-check.yml")["jobs"]["gate"]
    for key in _read(""):
        assert gate["outputs"][key] == f"${{{{ steps.info.outputs.{key} }}}}", key
    (info,) = [step for step in gate["steps"] if step.get("id") == "info"]
    assert "python3 bin/ci_config.py --pyproject pyproject.toml" in info["run"]


def test_docstring_names_every_key() -> None:
    """The usage text is the reference for the table."""
    doc = ci_config.__doc__ or ""
    for key in (*ci_config.DEFAULTS, *ci_config.CHECK_STRINGS, *ci_config.CHECK_FLAGS):
        assert f"\n  {key} = " in doc, key
