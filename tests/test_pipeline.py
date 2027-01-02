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
from pathlib import Path

import pytest
import update_devenv
from _devenv_common import FEATURES

_ROOT = Path(__file__).resolve().parent.parent
_STUB = "#!/bin/sh\nexit 0\n"
FEATURE_SETS = {
    "node-only": ("node", "node_root"),
    "python-only": ("python",),
    "defaults": ("common", "node", "node_root", "python"),
    "web": ("common", "node", "node_root", "web"),
    "frontend": ("common", "frontend", "node", "node_root", "web"),
    "vue": ("common", "frontend", "node", "node_root", "vue", "web"),
    "api-types": (
        "api_types",
        "common",
        "frontend",
        "node",
        "node_root",
        "python",
        "web",
    ),
    "no-python": ("common", "docker", "node", "node_root"),
    "no-node-root": ("common", "node"),
    "common-only": ("common",),
    "bash-docker": ("common", "docker"),
    "bash-docs": ("common", "docs"),
    "docs-python": ("common", "docs", "python"),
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


# Logs the tool's name, the directory it ran in and its arguments.
_RECORDING_STUB = """\
#!/bin/sh
echo "${0##*/} ${PWD##*/}: $*" >> "${0%/*}/calls.log"
"""
_VUE_APP_TEMPLATE = json.loads(
    (_ROOT / "merge" / "vue" / "frontend" / "package.json").read_text()
)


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
    assert lint == "tsc --noEmit && eslint_d --cache . && prettier --check ."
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


_DOCS_TEMPLATES = _ROOT / "merge" / "docs"


@pytest.mark.parametrize(
    "extra", [(), FEATURE_SETS["frontend"]], ids=["alone", "frontend"]
)
def test_docs_without_python_brings_nothing_of_pythons(
    child: Path, monkeypatch: pytest.MonkeyPatch, extra: tuple[str, ...]
) -> None:
    """A shell project gets the docs target and the one group uv needs for it."""
    _run_update(child, tuple({*FEATURE_SETS["bash-docs"], *extra}), monkeypatch)

    template = _DOCS_TEMPLATES / "pyproject-docs.toml"
    assert (child / "pyproject.toml").read_bytes() == template.read_bytes()
    assert (child / "zensical.toml").is_file()
    assert (child / ".readthedocs.yaml").is_file()
    assert "\ndocs:\n" in (child / "cfg" / "docs.mk").read_text()
    python_files = [
        path.relative_to(_ROOT / "copy" / "python")
        for path in (_ROOT / "copy" / "python").rglob("*.*")
    ]
    assert python_files
    assert not [path for path in python_files if (child / path).exists()]
    ignored = (child / ".gitignore").read_text().splitlines()
    assert {".venv*", "site/"} <= set(ignored)
    assert "__pycache__/" not in ignored


def test_docs_with_python_leaves_pyproject_to_pythons_merge(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The docs-only file adds nothing where python's merge holds the group."""
    (child / "pyproject.toml").write_text(_EXISTING_PROJECT["pyproject.toml"])
    _run_update(child, FEATURE_SETS["docs-python"], monkeypatch)

    text = (child / "pyproject.toml").read_text()
    assert "The tools `make docs` runs" not in text
    pyproject = tomllib.loads(text)
    assert pyproject["dependency-groups"]["docs"] == ["zensical~=0.1"]
    backend = pyproject["tool"]["uv"]["build-backend"]
    assert "zensical.toml" in backend["source-include"]


def test_both_docs_templates_hold_the_same_group() -> None:
    """A Zensical bump in one template must reach the other."""
    groups = [
        tomllib.loads((_DOCS_TEMPLATES / name).read_text())["dependency-groups"]
        for name in ("pyproject-docs.toml", "pyproject-template.toml")
    ]
    assert groups[0] == groups[1]


def test_adding_python_to_a_docs_project_merges_into_its_pyproject(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The docs-only file becomes an ordinary python project's, then settles."""
    _run_update(child, FEATURE_SETS["bash-docs"], monkeypatch)
    _run_update(child, FEATURE_SETS["docs-python"], monkeypatch)
    first = _snapshot(child)
    _run_update(child, FEATURE_SETS["docs-python"], monkeypatch)

    pyproject = tomllib.loads((child / "pyproject.toml").read_text())
    assert pyproject["dependency-groups"]["docs"] == ["zensical~=0.1"]
    assert {"build", "ci", "lint", "test"} <= pyproject["dependency-groups"].keys()
    assert pyproject["build-system"]["build-backend"] == "uv_build"
    assert "ruff" in pyproject["tool"]
    assert _snapshot(child) == first


@pytest.mark.parametrize("edited", [False, True], ids=["unchanged", "edited"])
def test_dropping_docs_deletes_what_it_brought(
    child: Path, monkeypatch: pytest.MonkeyPatch, *, edited: bool
) -> None:
    """Merged files still holding devenv's bytes go; one the project changed stays."""
    _run_update(child, FEATURE_SETS["bash-docs"], monkeypatch)
    pyproject = child / "pyproject.toml"
    if edited:
        pyproject.write_text(f'{pyproject.read_text()}mine = ["mine~=1.0"]\n')

    _run_update(child, FEATURE_SETS["common-only"], monkeypatch)

    for gone in ("cfg/docs.mk", ".readthedocs.yaml", "zensical.toml"):
        assert not (child / gone).exists(), gone
    assert pyproject.is_file() == edited


def test_dropping_docs_keeps_a_python_projects_pyproject(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A file an enabled feature merges stays, even one holding only docs' bytes."""
    (_DOCS_TEMPLATES / "pyproject-docs.toml").copy(child / "pyproject.toml")

    _run_update(child, FEATURE_SETS["python-only"], monkeypatch)

    pyproject = tomllib.loads((child / "pyproject.toml").read_text())
    assert "docs" not in pyproject["dependency-groups"]
    assert "ruff" in pyproject["tool"]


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


def test_frontend_without_web_fails_before_touching_the_project(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The root lints frontend/, which is browser code."""
    with pytest.raises(SystemExit, match="'frontend' requires 'web'"):
        _run_update(child, ("frontend", "node", "node_root"), monkeypatch)
    assert not any(child.iterdir())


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


def test_web_moves_the_browser_floor_to_its_own_file(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """One update ships the floor and its reader and drops the old key."""
    old = ["> 1%", "Firefox ESR", "last 2 versions", "not dead", "not op_mini all"]
    (child / "package.json").write_text(json.dumps({"browserslist": old}))

    _run_update(child, FEATURE_SETS["web"], monkeypatch)

    assert (child / ".browserslistrc").is_file()
    assert (child / "cfg" / "browser-floor.js").is_file()
    assert "browserslist" not in json.loads((child / "package.json").read_text())


# node_root shipped these to every project until 0.9.0 moved them to web.
_WEB_FILES = (".browserslistrc", "cfg/browser-floor.js")
_WEB_TEMPLATE = json.loads((_ROOT / "merge" / "web" / "package.json").read_text())


def _seed_080_node_root(project: Path, stamp: str | None) -> None:
    """Leave project as 0.8.0's node_root did, with that release's file bytes."""
    (project / "cfg").mkdir()
    for name in _WEB_FILES:
        (project / name).write_text(f"devenv 0.8.0's {name}\n")
    (project / "package.json").write_text(json.dumps(_WEB_TEMPLATE))
    if stamp:
        (project / ".devenv-version").write_text(f"{stamp}\n")


def _web_parts(project: Path) -> tuple[set[str], set[str], list[dict]]:
    """Return the packages, plugins and overrides of web's that project has."""
    package = json.loads((project / "package.json").read_text())
    prettier, shipped = package["prettier"], _WEB_TEMPLATE["prettier"]
    return (
        _WEB_TEMPLATE["devDependencies"].keys() & package["devDependencies"].keys(),
        {*shipped["plugins"]} & {*prettier["plugins"]},
        [item for item in shipped["overrides"] if item in prettier["overrides"]],
    )


def test_node_root_alone_ships_nothing_for_browsers(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project whose only JavaScript is its Node configs needs no web parts."""
    _run_update(child, FEATURE_SETS["node-only"], monkeypatch)

    for name in (*_WEB_FILES, "cfg/eslint.config.web.js", "bin/prettier-nginx.sh"):
        assert not (child / name).exists(), name
    assert _web_parts(child) == (set(), set(), [])


@pytest.mark.parametrize("stamp", ["0.8.0", None])
def test_a_project_without_web_loses_the_browser_parts(
    child: Path, monkeypatch: pytest.MonkeyPatch, stamp: str | None
) -> None:
    """Its floor, reader, packages and nginx formatting go in one update."""
    _seed_080_node_root(child, stamp)

    _run_update(child, FEATURE_SETS["node-only"], monkeypatch)
    first = _snapshot(child)
    _run_update(child, FEATURE_SETS["node-only"], monkeypatch)

    assert not [name for name in _WEB_FILES if (child / name).exists()]
    assert _web_parts(child) == (set(), set(), [])
    assert _snapshot(child) == first


@pytest.mark.parametrize("stamp", ["0.8.0", None])
def test_a_web_project_keeps_the_browser_parts(
    child: Path, monkeypatch: pytest.MonkeyPatch, stamp: str | None
) -> None:
    """The retired files come back as web's, and nothing leaves package.json."""
    _seed_080_node_root(child, stamp)

    _run_update(child, FEATURE_SETS["web"], monkeypatch)
    first = _snapshot(child)
    # An unstamped project gets every retirement again on its next update.
    if stamp is None:
        (child / ".devenv-version").unlink()
    _run_update(child, FEATURE_SETS["web"], monkeypatch)

    for name in _WEB_FILES:
        shipped = _ROOT / "copy" / "web" / name
        assert (child / name).read_bytes() == shipped.read_bytes(), name
    assert _web_parts(child) == (
        _WEB_TEMPLATE["devDependencies"].keys(),
        {*_WEB_TEMPLATE["prettier"]["plugins"]},
        _WEB_TEMPLATE["prettier"]["overrides"],
    )
    assert _snapshot(child) == first


@pytest.mark.parametrize("stamp", ["0.10.0", None])
def test_the_root_lint_takes_over_frontend(
    child: Path, monkeypatch: pytest.MonkeyPatch, stamp: str | None
) -> None:
    """A 0.10.0 frontend project loses both of devenv's frontend/ exclusions."""
    eslint = "eslint_d --cache --ignore-pattern frontend/"
    scripts = {
        "fix": f"{eslint} --fix . && prettier --write .",
        "lint": f"{eslint} . && prettier --check .",
    }
    (child / "package.json").write_text(json.dumps({"scripts": scripts}))
    (child / ".prettierignore").write_text("frontend\nfrontend/public\n")
    if stamp:
        (child / ".devenv-version").write_text(f"{stamp}\n")

    _run_update(child, FEATURE_SETS["frontend"], monkeypatch)
    first = _snapshot(child)
    _run_update(child, FEATURE_SETS["frontend"], monkeypatch)

    assert json.loads((child / "package.json").read_text())["scripts"] == {
        "fix": "eslint_d --cache --fix . && prettier --write .",
        "lint": "eslint_d --cache . && prettier --check .",
    }
    ignored = (child / ".prettierignore").read_text().splitlines()
    assert "frontend" not in ignored
    assert "frontend/public" in ignored
    assert _snapshot(child) == first


def test_frontend_brings_typescript_lint_but_no_typescript(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """typescript-eslint's peer range picks the root's TypeScript, not devenv."""
    _run_update(child, FEATURE_SETS["frontend"], monkeypatch)

    assert (child / "cfg" / "eslint.config.frontend.js").is_file()
    package = json.loads((child / "package.json").read_text())
    assert "typescript-eslint" in package["devDependencies"]
    # Either would reach into a frontend that runs another TypeScript.
    assert "typescript" not in package["devDependencies"]
    assert "overrides" not in package
    assert not (child / "frontend" / "package.json").exists()


def test_vue_ships_its_config_and_goes_with_it(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its plugins go into the root package.json, the app's packages into frontend's."""
    files = ("cfg/eslint.config.vue.js", "cfg/vue.mk", "frontend/package.json")
    template = json.loads((_ROOT / "merge" / "vue" / "package.json").read_text())

    _run_update(child, FEATURE_SETS["vue"], monkeypatch)

    assert all((child / name).is_file() for name in files)
    package = json.loads((child / "package.json").read_text())
    assert template["devDependencies"].keys() <= package["devDependencies"].keys()
    assert package["scripts"]["lint"] == "eslint_d --cache . && prettier --check ."
    app_package = json.loads((child / "frontend" / "package.json").read_text())
    assert app_package == _VUE_APP_TEMPLATE

    _run_update(child, FEATURE_SETS["frontend"], monkeypatch)

    assert not [name for name in files if (child / name).exists()]
    assert (child / "cfg" / "frontend.mk").is_file()


def test_vue_merges_its_packages_into_the_projects_frontend(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """An older spec is raised; everything else the project wrote stays."""
    stubs = child.parent / "stubs"
    for tool in ("bun", "bunx"):
        (stubs / tool).write_text(_RECORDING_STUB)
    scripts = {"build": "vite build", "test:ci": "vitest run"}
    package_json = child / "frontend" / "package.json"
    package_json.parent.mkdir()
    package_json.write_text(
        json.dumps(
            {
                "name": "demo-frontend",
                "scripts": scripts,
                "dependencies": {"pinia": "^3.0.0", "vue": "^3.4.0"},
                "devDependencies": {"vite": "^99.0.0"},
            }
        )
    )

    _run_update(child, FEATURE_SETS["vue"], monkeypatch)

    merged = json.loads(package_json.read_text())
    assert merged == {
        "name": "demo-frontend",
        "scripts": scripts,
        "dependencies": {"pinia": "^3.0.0", **_VUE_APP_TEMPLATE["dependencies"]},
        "devDependencies": {
            **_VUE_APP_TEMPLATE["devDependencies"],
            "vite": "^99.0.0",
        },
    }
    assert (stubs / "calls.log").read_text().splitlines() == [
        "bun project: install",
        "bun frontend: install",
        "bunx project: eslint --cache --fix package.json frontend/package.json",
        "bunx project: prettier --write package.json frontend/package.json",
    ]

    _run_update(child, FEATURE_SETS["frontend"], monkeypatch)

    assert json.loads(package_json.read_text()) == merged


def test_api_types_brings_the_generator_and_keeps_tools_off_its_output(
    child: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Its override joins the project's own, and its files go with the feature."""
    types = "frontend/src/api-schema.ts"
    (child / "package.json").write_text(
        json.dumps({"name": "demo", "overrides": {"typescript": "~6.0.3"}})
    )

    _run_update(child, FEATURE_SETS["api-types"], monkeypatch)

    package = json.loads((child / "package.json").read_text())
    assert "typed-openapi" in package["devDependencies"]
    assert package["overrides"] == {"tinypool": "^2.1.2", "typescript": "~6.0.3"}
    assert types in (child / ".prettierignore").read_text().splitlines()
    pyproject = tomllib.loads((child / "pyproject.toml").read_text())
    skip = pyproject["tool"]["codespell"]["skip"].split(",")
    assert {f"./{types}", "node_modules"} <= set(skip)
    shipped = [child / "bin/build-api-types.py", child / "cfg/api_types.mk"]
    assert all(path.is_file() for path in shipped)

    _run_update(child, ("python", *FEATURE_SETS["frontend"]), monkeypatch)

    assert not [path for path in shipped if path.exists()]


@pytest.mark.parametrize("edited", [False, True], ids=["unchanged", "edited"])
def test_dropping_node_deletes_the_files_it_shipped(
    child: Path, monkeypatch: pytest.MonkeyPatch, *, edited: bool
) -> None:
    """Turning node, node_root and web off removes their files, not changed ones."""
    _run_update(child, FEATURE_SETS["web"], monkeypatch)
    node_mk = child / "cfg" / "node.mk"
    if edited:
        node_mk.write_text(f"{node_mk.read_text()}# The project's own line.\n")

    _run_update(child, FEATURE_SETS["common-only"], monkeypatch)

    for gone in (
        ".browserslistrc",
        "bin/kill-eslint_d.sh",
        "cfg/browser-floor.js",
        "cfg/eslint.config.base.js",
        "cfg/eslint.config.web.js",
        "cfg/node_root.mk",
        "cfg/web.mk",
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
    return _ROOT / "copy" / "ci" / "bin"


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
