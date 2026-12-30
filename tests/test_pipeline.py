"""
The whole update pipeline, run twice on a scratch child project.

update-devenv is meant to be re-run at any time, so a second run must leave
every file exactly as the first left it. bun, bunx, git and pkill are stubbed
out: their effects are not under devenv's control, and the merges and copies
are. A real pkill would stop every eslint_d on the machine.
"""

import json
import os
import stat
import tomllib
lazy from pathlib import Path

import pytest
import update_devenv
from _devenv_common import FEATURES

_STUB = "#!/bin/sh\nexit 0\n"
FEATURE_SETS = {
    "node-only": ("node", "node_root"),
    "python-only": ("python",),
    "defaults": ("common", "node", "node_root", "python"),
    "no-python": ("common", "docker", "node", "node_root"),
    "no-node-root": ("common", "node"),
    "common-only": ("common",),
    "bash-docker": ("common", "docker"),
    "django-no-frontend": ("django", "python"),
    "all": tuple(FEATURES),
}
# A project that already has its own values in every merged file.
_EXISTING_PROJECT = {
    "pyproject.toml": """\
[project]
name = "demo"
description = "A demo, with commas, in prose"
version = "1.0.0"

[[project.authors]]
name = "Someone Else"
email = "someone@example.com"

[tool.pytest]
addopts = ["-ra", "--strict-markers", "--cov"]
""",
    "package.json": json.dumps(
        {
            "name": "demo",
            "scripts": {"lint": "tsc --noEmit && eslint_d --cache ."},
        },
        indent=2,
    )
    + "\n",
    "zensical.toml": (
        '# The demo\'s docs.\n[project]\nsite_name = "Demo"\nnav = ["index.md"]\n'
    ),
}


def _stub_tools(bin_dir: Path) -> None:
    bin_dir.mkdir()
    for tool in ("bun", "bunx", "git", "pkill"):
        stub = bin_dir / tool
        stub.write_text(_STUB)
        stub.chmod(stub.stat().st_mode | stat.S_IXUSR)


def _snapshot(project: Path) -> dict[str, bytes]:
    return {
        str(path.relative_to(project)): path.read_bytes()
        for path in sorted(project.rglob("*"))
        if path.is_file()
    }


def _run_update(project: Path, features: tuple[str, ...], mp: pytest.MonkeyPatch):
    for feature in FEATURES:
        mp.delenv(f"DEVENV_{feature.upper()}", raising=False)
    for feature in features:
        mp.setenv(f"DEVENV_{feature.upper()}", "1")
    mp.chdir(project)
    update_devenv.main()


@pytest.fixture
def child(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return an empty child project dir with bun, bunx, git and pkill stubbed."""
    _stub_tools(tmp_path / "stubs")
    monkeypatch.setenv("PATH", f"{tmp_path / 'stubs'}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.delenv("DEVENV_SRC", raising=False)
    project = tmp_path / "project"
    project.mkdir()
    return project


@pytest.mark.parametrize("seed", ["empty", "existing"])
@pytest.mark.parametrize("features", FEATURE_SETS.values(), ids=FEATURE_SETS.keys())
def test_second_run_changes_nothing(
    child: Path,
    monkeypatch: pytest.MonkeyPatch,
    features: tuple[str, ...],
    seed: str,
) -> None:
    """Every file a first run writes is a fixed point of the next run."""
    if seed == "existing":
        for name, text in _EXISTING_PROJECT.items():
            (child / name).write_text(text)

    _run_update(child, features, monkeypatch)
    first = _snapshot(child)
    _run_update(child, features, monkeypatch)

    assert _snapshot(child) == first


def test_first_run_keeps_the_projects_own_values(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Merging adds devenv's values without rewriting the project's."""
    for name, text in _EXISTING_PROJECT.items():
        (child / name).write_text(text)

    _run_update(child, FEATURE_SETS["all"], monkeypatch)

    pyproject = tomllib.loads((child / "pyproject.toml").read_text())
    assert pyproject["project"]["description"] == "A demo, with commas, in prose"
    assert pyproject["project"]["authors"] == [
        {"name": "Someone Else", "email": "someone@example.com"}
    ]
    assert pyproject["tool"]["pytest"]["addopts"][:3] == [
        "-ra",
        "--strict-markers",
        "--cov",
    ]
    lint = json.loads((child / "package.json").read_text())["scripts"]["lint"]
    assert lint == (
        "tsc --noEmit && eslint_d --cache --ignore-pattern frontend/ ."
        " && prettier --check ."
    )
    assert (child / "zensical.toml").read_text().startswith("# The demo's docs.\n")


def test_project_zensical_toml_survives_two_runs(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The docs merge keeps the project's comment, site_name and nav."""
    (child / "zensical.toml").write_text(_EXISTING_PROJECT["zensical.toml"])

    for _ in range(2):
        _run_update(child, ("docs", "python"), monkeypatch)

    text = (child / "zensical.toml").read_text()
    assert text.startswith("# The demo's docs.\n[project]\n")
    project = tomllib.loads(text)["project"]
    assert project["site_name"] == "Demo"
    assert project["nav"] == ["index.md"]
    assert project["docs_dir"] == "docs"


@pytest.mark.parametrize(
    ("features", "stopped"), [(("common", "node"), True), (("python",), False)]
)
def test_update_stops_eslint_d_with_the_node_feature(
    child: Path,
    monkeypatch: pytest.MonkeyPatch,
    features: tuple[str, ...],
    *,
    stopped: bool,
) -> None:
    """A running eslint_d would keep linting with the config it loaded."""
    log = child.parent / "pkill.log"
    (child.parent / "stubs" / "pkill").write_text(f'#!/bin/sh\necho "$@" >> "{log}"\n')
    (child / ".eslintcache").write_text("{}")

    _run_update(child, features, monkeypatch)

    assert log.is_file() == stopped
    assert (child / ".eslintcache").is_file() != stopped


# A cfg/docs.mk from before the feature .mk files exported DEVENV_<FEATURE>.
_FLAGLESS_DOCS_MK = """\
.PHONY: docs
## Build doc site
## @category Docs
docs:
\tuv run --only-group docs --no-dev mkdocs build --strict --site-dir docs/site

.PHONY: docs-server
## Run the docs server
## @category Docs
docs-server:
\tuv run --only-group docs --no-dev mkdocs serve --open --dirty
"""


def test_makefile_include_enables_a_feature_without_its_flag(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An included cfg/docs.mk too old to export DEVENV_DOCS still gets docs."""
    (child / "Makefile").write_text("include cfg/python.mk\ninclude cfg/docs.mk\n")
    (child / "cfg").mkdir()
    (child / "cfg" / "docs.mk").write_text(_FLAGLESS_DOCS_MK)

    _run_update(child, ("python",), monkeypatch)

    assert (child / "zensical.toml").is_file()
    assert (child / "cfg" / "docs.mk").read_text().startswith("DEVENV_DOCS := 1\n")
    assert "site/" in (child / ".gitignore").read_text().splitlines()


def test_no_features_fails_before_touching_the_project(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Run outside make, it says how to run it instead of half-updating."""
    with pytest.raises(SystemExit, match="make update-devenv"):
        _run_update(child, (), monkeypatch)
    assert not any(child.iterdir())


def test_a_bash_only_child_gets_no_python_or_node_ignores(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Common's .gitignore holds only what every project leaves behind."""
    _run_update(child, FEATURE_SETS["common-only"], monkeypatch)

    lines = (child / ".gitignore").read_text().splitlines()
    assert ".DS_Store" in lines
    assert "__pycache__/" not in lines
    assert "node_modules" not in lines
    assert not (child / ".prettierignore").exists()


def test_unmet_requirement_fails_before_touching_the_project(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """gha_std without ci would ship a workflow that calls missing ones."""
    with pytest.raises(SystemExit, match="'gha_std' requires 'ci'"):
        _run_update(child, ("gha_std", "python"), monkeypatch)
    assert not any(child.iterdir())


def test_missing_bun_fails_before_touching_the_project(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A node feature needs bun; say so first, not after files have changed."""
    monkeypatch.setenv("PATH", str(child.parent / "stubs" / "none"))
    with pytest.raises(SystemExit, match="bun"):
        _run_update(child, ("node", "node_root"), monkeypatch)
    assert not any(child.iterdir())


def test_node_root_moves_the_browser_floor_to_its_own_file(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One update ships the floor and its reader and drops the old key."""
    old = ["> 1%", "Firefox ESR", "last 2 versions", "not dead", "not op_mini all"]
    (child / "package.json").write_text(json.dumps({"browserslist": old}))

    _run_update(child, ("common", "node", "node_root"), monkeypatch)

    assert (child / ".browserslistrc").is_file()
    assert (child / "cfg" / "browser-floor.js").is_file()
    assert "browserslist" not in json.loads((child / "package.json").read_text())


@pytest.mark.parametrize("edited", [False, True], ids=["unchanged", "edited"])
def test_dropping_node_deletes_the_files_it_shipped(
    child: Path, monkeypatch: pytest.MonkeyPatch, *, edited: bool
) -> None:
    """Turning node and node_root off removes their files, not changed ones."""
    _run_update(child, ("common", "node", "node_root"), monkeypatch)
    node_mk = child / "cfg" / "node.mk"
    if edited:
        node_mk.write_text(f"{node_mk.read_text()}# The project's own line.\n")

    _run_update(child, FEATURE_SETS["common-only"], monkeypatch)

    for gone in (
        ".browserslistrc",
        "bin/kill-eslint_d.sh",
        "cfg/browser-floor.js",
        "cfg/eslint.config.base.js",
        "cfg/node_root.mk",
    ):
        assert not (child / gone).exists()
    assert node_mk.is_file() == edited
    assert (child / "bin" / "fix.sh").is_file()


# python shipped these into every python project until 0.6.1, when they moved
# to ci; 0.6.0 added release_discord.py.
_RELEASE_SCRIPTS = ("release-tag.sh", "release_info.py", "release_discord.py")
_RELEASE_STAMPS = ("0.5.2", "0.6.0")
_RELEASE_PYPROJECT = """\
[tool.ruff.lint.per-file-ignores]
"bin/release_info.py" = ["T201"]
"""


def _ci_bin() -> Path:
    return Path(__file__).resolve().parent.parent / "copy" / "ci" / "bin"


def _seed_release_scripts(project: Path, stamp: str) -> None:
    """Leave project as python's update to stamp left it: 0.6.0's copies are ci's."""
    (project / "bin").mkdir()
    for name in _RELEASE_SCRIPTS:
        if stamp == "0.6.0":
            (_ci_bin() / name).copy(project / "bin" / name, preserve_metadata=True)
        elif name != "release_discord.py":
            (project / "bin" / name).write_text(f"# devenv {stamp}'s {name}\n")
    (project / ".devenv-version").write_text(f"{stamp}\n")
    (project / "pyproject.toml").write_text(_RELEASE_PYPROJECT)


def _per_file_ignores(project: Path) -> dict[str, list[str]]:
    pyproject = tomllib.loads((project / "pyproject.toml").read_text())
    return pyproject["tool"]["ruff"]["lint"]["per-file-ignores"]


@pytest.mark.parametrize("stamp", _RELEASE_STAMPS)
def test_a_project_without_ci_loses_the_release_scripts(
    child: Path, monkeypatch: pytest.MonkeyPatch, stamp: str
) -> None:
    """Whatever bytes its copies hold, a python project drops them and their ignore."""
    _seed_release_scripts(child, stamp)

    _run_update(child, FEATURE_SETS["python-only"], monkeypatch)
    first = _snapshot(child)
    _run_update(child, FEATURE_SETS["python-only"], monkeypatch)

    assert not [name for name in _RELEASE_SCRIPTS if (child / "bin" / name).exists()]
    assert "bin/release_info.py" not in _per_file_ignores(child)
    assert _snapshot(child) == first


@pytest.mark.parametrize("stamp", _RELEASE_STAMPS)
def test_a_ci_project_keeps_the_release_scripts(
    child: Path, monkeypatch: pytest.MonkeyPatch, stamp: str
) -> None:
    """A ci project ends with ci's copies, executable, and keeps their ignore."""
    _seed_release_scripts(child, stamp)

    _run_update(child, ("ci", "python"), monkeypatch)
    first = _snapshot(child)
    _run_update(child, ("ci", "python"), monkeypatch)

    for name in _RELEASE_SCRIPTS:
        script = child / "bin" / name
        assert script.read_bytes() == (_ci_bin() / name).read_bytes(), name
        assert os.access(script, os.X_OK), name
    assert _per_file_ignores(child)["bin/release_info.py"] == ["T201"]
    assert _snapshot(child) == first
