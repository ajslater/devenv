"""
Retiring config that devenv used to ship.

A child repo sheds these on its next update-devenv:

- update_devenv deletes the files listed in remove_files.txt.
- merge_dotfiles drops the lines in remove_dotfile_lines.txt from every merged
  dotfile.
- merge_toml --remove-values drops the values in each enabled feature's
  merge/<feature>/pyproject-template.remove.toml from pyproject.toml's arrays
  and comma-delimited strings, dropping any it empties, gives each key that
  holds a scalar it lists the template's current value, or drops it where the
  template has none, and drops each table it lists empty. The docs feature's
  merge/docs/zensical.remove.toml does the same for zensical.toml.
- merge_package_json --remove-values drops the values in
  merge/node_root/package.remove.json from package.json's arrays and the
  commands it lists from package.json's scripts.
- merge_package_json --remove drops the packages in remove_node_packages.txt
  from every dependency section of package.json.
- merge_yaml --remove-values drops the list items in
  merge/docs/.readthedocs.remove.yaml from .readthedocs.yaml, and the mappings
  that empties, and gives each scalar it lists that .readthedocs.yaml still
  holds the template's current value, or drops it where the template has none.
"""

import importlib
import json
import sys
from pathlib import Path
lazy from collections.abc import Sequence
lazy from typing import Any

import pytest
import update_devenv
from _devenv_common import FEATURES, parse_version, read_lines
lazy import tomlkit

from scripts import merge_package_json, merge_toml, merge_yaml

_ROOT = Path(__file__).resolve().parent.parent
_PYPROJECT_REMOVE = _ROOT / "merge" / "python" / "pyproject-template.remove.toml"
_PYPROJECT_TEMPLATE = _ROOT / "merge" / "python" / "pyproject-template.toml"
_TOML_TEMPLATES = sorted(
    path
    for path in (_ROOT / "merge").glob("*/*.toml")
    if ".remove" not in path.suffixes
)
_ZENSICAL_TEMPLATE = _ROOT / "merge" / "docs" / "zensical.toml"
_DOCS_PYPROJECT_TEMPLATE = _ROOT / "merge" / "docs" / "pyproject-template.toml"
_PACKAGE_REMOVE = _ROOT / "merge" / "node_root" / "package.remove.json"
_PACKAGE_TEMPLATE = _ROOT / "merge" / "node_root" / "package.json"
_PACKAGE_INIT_TEMPLATE = _ROOT / "init" / "node_root" / "package.json"
_FRONTEND_PACKAGE_TEMPLATE = _ROOT / "merge" / "frontend" / "package.json"
_FRONTEND_PACKAGE_REMOVE = _ROOT / "merge" / "frontend" / "package.remove.json"
_FRONTEND_ESLINT = "eslint_d --cache --ignore-pattern frontend/"
_READTHEDOCS_REMOVE = _ROOT / "merge" / "docs" / ".readthedocs.remove.yaml"
_READTHEDOCS_TEMPLATE = _ROOT / "merge" / "docs" / ".readthedocs.yaml"
_SH_PLUGIN = "prettier-plugin-sh"
_SH_OVERRIDE = {"files": ["**/*Dockerfile"], "options": {"parser": "sh"}}
_XSD_OVERRIDE = {"files": ["**/*.xsd"], "options": {"printWidth": 120}}
# merge_dotfiles imports its sibling _devenv_common as a top-level module.
sys.path.insert(0, str(_ROOT / "scripts"))
merge_dotfiles = importlib.import_module("merge_dotfiles")

_PYPROJECT = """\
[tool.uv.build-backend]
source-include = [
  ".circlci/**",
  "NEWS.md",
  "bin/**",
]
other = [".circlci/**"]
"""


# ---------------------------------------------------------------------------
# Dotfiles
# ---------------------------------------------------------------------------


def test_retired_dotfile_lines_are_dropped(tmp_path: Path) -> None:
    """A retired line leaves the project's file; its own lines stay."""
    templates = tmp_path / "merge"
    (templates / "common").mkdir(parents=True)
    (templates / "common" / ".prettierignore").write_text("node_modules\n")
    project = tmp_path / "project"
    project.mkdir()
    (project / ".prettierignore").write_text(".circleci\nmine\n")

    merge_dotfiles.merge_dotfiles(
        templates, project, ["common"], frozenset({".circleci"})
    )

    assert (project / ".prettierignore").read_text() == "mine\nnode_modules\n"


def test_devenv_retires_circleci() -> None:
    """remove_dotfile_lines.txt retires the CircleCI directory."""
    assert ".circleci" in merge_dotfiles.read_retired_lines(_ROOT)


def test_devenv_stops_ignoring_snapshots() -> None:
    """A child from before 0.2.11 drops __snapshots__ once, then may re-add it."""
    assert "__snapshots__" in merge_dotfiles.read_retired_lines(_ROOT, (0, 2, 10))
    assert "__snapshots__" not in merge_dotfiles.read_retired_lines(_ROOT, (0, 2, 11))


def test_devenv_stops_ignoring_frontend() -> None:
    """A child from before 0.11.0 drops the line once, then may re-add it."""
    assert "frontend" in merge_dotfiles.read_retired_lines(_ROOT, (0, 10, 0))
    assert "frontend" not in merge_dotfiles.read_retired_lines(_ROOT, (0, 11, 0))


def test_no_template_ships_a_retired_line() -> None:
    """A template that still shipped a retired line would fight the retirement."""
    retired = merge_dotfiles.read_retired_lines(_ROOT)
    for template in sorted((_ROOT / "merge").glob("*/.*")):
        if template.is_file() and merge_dotfiles._is_dotfile(template.name):  # noqa: SLF001
            shipped = set(template.read_text().splitlines())
            assert not shipped & retired, template


# ---------------------------------------------------------------------------
# pyproject.toml
# ---------------------------------------------------------------------------


def test_remove_values_drops_only_listed_values() -> None:
    """Only the listed value at the listed key path goes; formatting stays."""
    doc = tomlkit.parse(_PYPROJECT)
    retired = tomlkit.parse("""\
[tool.uv.build-backend]
source-include = [".circlci/**"]

[tool.missing]
key = ["x"]
""")

    merge_toml.remove_values(doc, retired)

    backend = doc["tool"]["uv"]["build-backend"]
    assert backend["source-include"] == ["NEWS.md", "bin/**"]
    assert backend["other"] == [".circlci/**"]
    assert '\n  "NEWS.md",\n  "bin/**",\n' in tomlkit.dumps(doc)


def test_remove_values_keeps_whether_an_array_ends_in_a_comma() -> None:
    """Dropping an array's last item keeps whether the array ends in a comma."""
    doc = tomlkit.parse("""\
[tool.a]
bare = [
  "a",
  "b",
  "c"
]
comma = [
  "a",
  "b",
  "c",
]
""")
    retired = tomlkit.parse('[tool.a]\nbare = ["c"]\ncomma = ["c"]\n')

    merge_toml.remove_values(doc, retired)

    assert (
        tomlkit.dumps(doc)
        == """\
[tool.a]
bare = [
  "a",
  "b"
]
comma = [
  "a",
  "b",
]
"""
    )


def test_remove_values_drops_items_from_comma_delimited_strings() -> None:
    """A retired item leaves a comma-delimited string; the rest keep their order."""
    doc = tomlkit.parse('[tool.codespell]\nskip = "z,.*,a,.*/*"\nother = "z,.*"\n')
    retired = tomlkit.parse('[tool.codespell]\nskip = [".*", ".*/*"]\n')

    merge_toml.remove_values(doc, retired)

    assert doc["tool"]["codespell"]["skip"] == "z,a"
    assert doc["tool"]["codespell"]["other"] == "z,.*"


def test_remove_values_drops_keys_holding_a_retired_scalar() -> None:
    """A retired scalar drops its key, and the table it empties, only on a match."""
    doc = tomlkit.parse("[tool.a]\nflag = true\n\n[tool.b]\nflag = false\n")
    retired = tomlkit.parse("[tool.a]\nflag = true\n\n[tool.b]\nflag = true\n")

    merge_toml.remove_values(doc, retired)

    assert "a" not in doc["tool"]
    assert doc["tool"]["b"]["flag"] is False


def test_remove_values_gives_a_retired_scalar_the_default() -> None:
    """
    A retired scalar takes defaults' value in place, comment and all.

    Without a value in defaults, its key goes.
    """
    doc = tomlkit.parse('[tool.a]\nx = "old"  # mine\ny = "old"\nz = "old"\n')
    retired = tomlkit.parse('[tool.a]\nx = "old"\ny = "old"\n')
    defaults = tomlkit.parse('[tool.a]\nx = "new"\n')

    merge_toml.remove_values(doc, retired, defaults)

    assert tomlkit.dumps(doc) == '[tool.a]\nx = "new"  # mine\nz = "old"\n'


def test_remove_values_keeps_the_items_defaults_holds() -> None:
    """A retired item that defaults holds stays, in an array or a comma list."""
    doc = tomlkit.parse('[tool.a]\nx = ["old", "kept", "mine"]\ny = "old,kept"\n')
    retired = tomlkit.parse('[tool.a]\nx = ["old", "kept"]\ny = ["old", "kept"]\n')
    defaults = tomlkit.parse('[tool.a]\nx = ["kept"]\ny = "kept"\n')

    merge_toml.remove_values(doc, retired, defaults)

    assert tomlkit.dumps(doc) == '[tool.a]\nx = ["kept", "mine"]\ny = "kept"\n'


def test_remove_values_drops_tables_retired_empty() -> None:
    """An empty retired table drops the table at its key path, whatever it holds."""
    doc = tomlkit.parse("""\
[tool.a]
keep = true

[tool.a.b]
flag = true

[tool.c.d]
flag = true

[tool.e]
flag = true
""")
    retired = tomlkit.parse("[tool.a.b]\n\n[tool.c.d]\n\n[tool.missing]\n")

    merge_toml.remove_values(doc, retired)

    assert tomlkit.dumps(doc) == "[tool.a]\nkeep = true\n\n[tool.e]\nflag = true\n"


def test_merge_toml_cli_retires_pytest_ini_options(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Pytest refuses [tool.pytest.ini_options] beside the template's [tool.pytest]."""
    project = tmp_path / "pyproject.toml"
    project.write_text(
        '[tool.pytest.ini_options]\naddopts = "-ra"\ntestpaths = ["tests"]\n'
    )
    argv = ["merge_toml.py", str(_PYPROJECT_TEMPLATE), str(project)]
    argv += ["-o", str(project), "--remove-values", str(_PYPROJECT_REMOVE)]
    monkeypatch.setattr(sys, "argv", argv)

    merge_toml.main()

    pytest_table = tomlkit.parse(project.read_text())["tool"]["pytest"]
    assert "ini_options" not in pytest_table
    assert "--strict-config" in pytest_table["addopts"]


def test_merge_toml_cli_retires_codespell_hidden_skips(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A project sheds the codespell globs that skipped its whole tree."""
    project = tmp_path / "pyproject.toml"
    project.write_text(
        '[tool.codespell]\ncheck-hidden = true\nskip = "*~,.*,.*/*,comics,uv.lock"\n'
    )
    argv = ["merge_toml.py", str(_PYPROJECT_TEMPLATE), str(project)]
    argv += ["-o", str(project), "--remove-values", str(_PYPROJECT_REMOVE)]
    monkeypatch.setattr(sys, "argv", argv)

    merge_toml.main()

    codespell = tomlkit.parse(project.read_text())["tool"]["codespell"]
    assert "check-hidden" not in codespell
    skip = codespell["skip"].split(",")
    assert not {".*", ".*/*"} & set(skip)
    assert "comics" in skip


def test_merge_toml_cli_remove(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """--remove-values applies pyproject-template.remove.toml after the merge."""
    template = tmp_path / "template.toml"
    template.write_text('[tool.uv.build-backend]\nsource-include = ["NEWS.md"]\n')
    project = tmp_path / "pyproject.toml"
    project.write_text(_PYPROJECT)
    argv = ["merge_toml.py", str(template), str(project), "-o", str(project)]
    argv += ["--remove-values", str(_PYPROJECT_REMOVE)]
    monkeypatch.setattr(sys, "argv", argv)

    merge_toml.main()

    merged = tomlkit.parse(project.read_text())
    source_include = merged["tool"]["uv"]["build-backend"]["source-include"]
    assert ".circlci/**" not in source_include
    assert "NEWS.md" in source_include


def test_remove_values_prunes_emptied_keys() -> None:
    """
    An array or string emptied by retirement goes; one with a survivor stays.

    Only keys on a retired path are pruned, so an intentionally empty array
    elsewhere is untouched.
    """
    doc = tomlkit.parse("""\
[tool.a]
gone = ["x"]
gone_csv = "x,y"
kept = ["x", "y"]
empty = []
""")
    retired = tomlkit.parse("""\
[tool.a]
gone = ["x"]
gone_csv = ["x", "y"]
kept = ["x"]
""")

    merge_toml.remove_values(doc, retired)

    assert tomlkit.dumps(doc) == '[tool.a]\nkept = ["y"]\nempty = []\n'


def test_complexipy_exclude_is_retired(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """
    Every value the template shipped in complexipy's exclude matched nothing.

    update-devenv drops them, and the key with them unless the project added
    its own value.
    """
    shipped = tomlkit.parse(_PYPROJECT_REMOVE.read_text())["tool"]["complexipy"]
    project = tmp_path / "pyproject.toml"
    for own, expected in (([], None), (["migrations/**"], ["migrations/**"])):
        exclude = [*shipped["exclude"], *own]
        table = {"failed": True, "paths": ["pkg", "tests"], "exclude": exclude}
        project.write_text(tomlkit.dumps({"tool": {"complexipy": table}}))
        argv = ["merge_toml.py", str(_PYPROJECT_TEMPLATE), str(project)]
        argv += ["-o", str(project), "--remove-values", str(_PYPROJECT_REMOVE)]
        monkeypatch.setattr(sys, "argv", argv)

        merge_toml.main()

        merged = tomlkit.parse(project.read_text())["tool"]["complexipy"]
        assert merged.get("exclude") == expected
        assert merged["paths"] == ["pkg", "tests"]


def _pyproject_merge() -> update_devenv.ConfigMerge:
    return next(m for m in update_devenv.CONFIG_MERGES if m.output == "pyproject.toml")


def test_docs_retires_mkdocs_from_pyproject(tmp_path: Path) -> None:
    """
    A docs project sheds the mkdocs specs and the mkdocs source-include entries.

    The docs group keeps the project's own specs and gains Zensical.
    """
    retired = [
        "mkdocs.yml",
        "docs/requirements.txt",
        "docs/style.css",
        "docs/style.material.css",
        "docs/style.mkdocs.css",
        "docs/style.readthedocs.css",
    ]
    project = {
        "dependency-groups": {
            "docs": ["mkapi~=4.4", "mkdocs~=1.6", "mkdocs-minify-plugin~=0.8"]
        },
        "tool": {
            "uv": {
                "build-backend": {
                    "source-include": [".readthedocs.yaml", "docs/**", *retired]
                }
            }
        },
    }
    (tmp_path / "pyproject.toml").write_text(tomlkit.dumps(project))

    update_devenv.merge_config(_ROOT, tmp_path, ["python", "docs"], _pyproject_merge())

    merged = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    assert merged["dependency-groups"]["docs"] == ["mkapi~=4.4", "zensical~=0.1"]
    source_include = merged["tool"]["uv"]["build-backend"]["source-include"]
    assert not set(retired) & set(source_include)
    assert {".readthedocs.yaml", "docs/**", "zensical.toml"} <= set(source_include)


@pytest.mark.parametrize(
    ("docs", "kept"),
    [
        # What devenv 0.3.0 through 0.4.2 merged into every python project.
        (["zensical~=0.1"], None),
        # What it merged before 0.3.0.
        (["mkdocs~=1.6", "mkdocs-minify-plugin~=0.8"], None),
        (["sphinx~=8.0", "zensical~=0.1"], ["sphinx~=8.0"]),
    ],
)
def test_a_project_without_docs_drops_zensical(
    tmp_path: Path, docs: list[str], kept: list[str] | None
) -> None:
    """Only the docs feature brings Zensical; the project's own specs stay."""
    project = {"dependency-groups": {"test": ["mine~=1.0"], "docs": docs}}
    (tmp_path / "pyproject.toml").write_text(tomlkit.dumps(project))

    update_devenv.merge_config(_ROOT, tmp_path, ["python"], _pyproject_merge())

    groups = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    assert groups["dependency-groups"].get("docs") == kept


@pytest.mark.parametrize(
    ("features", "kept"),
    [
        (["python"], ["mine~=1.0"]),
        # django's template ships its own spec, which replaces the old one.
        (["django", "python"], ["djlint~=1.39", "mine~=1.0"]),
    ],
    ids=["no-django", "django"],
)
def test_only_a_django_project_keeps_djlint(
    tmp_path: Path, features: list[str], kept: list[str]
) -> None:
    """The djlint that pre-devenv boilerplate listed leaves a project without django."""
    project = {"dependency-groups": {"lint": ["djlint~=1.3.dev0", "mine~=1.0"]}}
    (tmp_path / "pyproject.toml").write_text(tomlkit.dumps(project))

    update_devenv.merge_config(_ROOT, tmp_path, features, _pyproject_merge())

    lint = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    own = [spec for spec in lint["dependency-groups"]["lint"] if spec in kept]
    assert sorted(own) == kept
    assert "djlint~=1.3.dev0" not in lint["dependency-groups"]["lint"]


# Where each of python's tools was told to skip frontend/ until 0.9.2 moved the
# entries to the frontend feature.
_FRONTEND_ENTRIES = {
    ("tool", "basedpyright", "exclude"): "frontend",
    ("tool", "coverage", "run", "omit"): "frontend/*",
    ("tool", "radon", "exclude"): "frontend/*",
    ("tool", "ruff", "extend-exclude"): "frontend",
    ("tool", "ty", "src", "exclude"): "frontend",
    ("tool", "uv", "build-backend", "source-exclude"): "frontend/node_modules",
    ("tool", "uv", "build-backend", "source-include"): "frontend/**",
    ("tool", "vulture", "exclude"): "*/frontend/*",
}


def _frontend_project() -> dict[str, Any]:
    """Return a pyproject that holds every frontend entry beside one of its own."""
    project: dict[str, Any] = {}
    for key_path, entry in _FRONTEND_ENTRIES.items():
        table = project
        for key in key_path[:-1]:
            table = table.setdefault(key, {})
        radon = key_path[-2] == "radon"
        table[key_path[-1]] = f"mine/*,{entry}" if radon else ["mine", entry]
    return project


def _items(doc: Any, key_path: tuple[str, ...]) -> list[str]:
    """Return the array or comma-delimited string at key_path as a list."""
    for key in key_path:
        doc = doc[key]
    return doc.split(",") if isinstance(doc, str) else list(doc)


@pytest.mark.parametrize(
    "features",
    [["python"], ["frontend", "python"]],
    ids=["no-frontend", "frontend"],
)
def test_only_a_frontend_project_keeps_the_frontend_entries(
    tmp_path: Path, features: list[str]
) -> None:
    """A project without frontend drops each entry and keeps its own beside it."""
    kept = "frontend" in features
    (tmp_path / "pyproject.toml").write_text(tomlkit.dumps(_frontend_project()))

    update_devenv.merge_config(_ROOT, tmp_path, features, _pyproject_merge())

    merged = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    for key_path, entry in _FRONTEND_ENTRIES.items():
        items = _items(merged, key_path)
        assert (entry in items) is kept, key_path
        assert items[0].startswith("mine"), key_path


def test_python_alone_ships_no_frontend_entry(tmp_path: Path) -> None:
    """A new python project gets none of them; with frontend it gets them all."""
    update_devenv.merge_config(_ROOT, tmp_path, ["python"], _pyproject_merge())

    assert "frontend" not in (tmp_path / "pyproject.toml").read_text()

    (tmp_path / "pyproject.toml").unlink()
    features = ["frontend", "python"]
    update_devenv.merge_config(_ROOT, tmp_path, features, _pyproject_merge())

    merged = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    for key_path, entry in _FRONTEND_ENTRIES.items():
        assert entry in _items(merged, key_path), key_path


def test_a_new_docs_project_gets_zensical(tmp_path: Path) -> None:
    """Without a pyproject.toml, docs' template is the last file and still ships."""
    features = ["python", "django", "frontend", "docs"]

    update_devenv.merge_config(_ROOT, tmp_path, features, _pyproject_merge())

    merged = tomlkit.parse((tmp_path / "pyproject.toml").read_text())
    assert merged["dependency-groups"]["docs"] == ["zensical~=0.1"]


def _implied(feature: str) -> set[str]:
    """Return feature and every feature it requires, however indirectly."""
    implied = {feature}
    for required in FEATURES[feature].requires:
        implied |= _implied(required)
    return implied


@pytest.mark.parametrize(
    "template",
    _TOML_TEMPLATES,
    ids=lambda path: f"{path.parent.name}/{path.name}",
)
def test_template_ships_no_retired_value(template: Path) -> None:
    """
    No remove file may retire what a template merged wherever it applies ships.

    A feature's remove file applies wherever the feature does and the template's
    file is merged, and so do the templates of the features it requires and of
    the one that owns the merge: docs' pyproject-template.remove.toml faces both
    docs' and python's pyproject-template.toml. Retiring what one of
    those ships would never take. python's may retire what only docs ships,
    which a project keeps exactly when it enables docs.
    """
    doc = tomlkit.parse(template.read_text())
    before = tomlkit.dumps(doc)
    owners = {
        merge.feature
        for merge in update_devenv.CONFIG_MERGES
        if merge.template == template.name
    }
    removes = sorted(
        remove
        for remove in (_ROOT / "merge").glob(f"*/{template.stem}.remove.toml")
        if template.parent.name in _implied(remove.parent.name) | owners
    )
    if template in (_ZENSICAL_TEMPLATE, _DOCS_PYPROJECT_TEMPLATE):
        assert removes

    for remove in removes:
        merge_toml.remove_values(doc, tomlkit.parse(remove.read_text()))

    assert tomlkit.dumps(doc) == before


# ---------------------------------------------------------------------------
# zensical.toml
# ---------------------------------------------------------------------------


def _zensical_merge() -> update_devenv.ConfigMerge:
    return next(m for m in update_devenv.CONFIG_MERGES if m.output == "zensical.toml")


@pytest.mark.parametrize(
    ("primary", "expected"), [("deep purple", "indigo"), ("teal", "teal")]
)
def test_zensical_primary_moves_to_indigo(
    tmp_path: Path, primary: str, expected: str
) -> None:
    """
    The 0.3.1 template's primary gives way to zensical.org's; a child's own stays.

    The swap keeps the line in place and settles in one update.
    """
    palette = (
        '[project.theme.palette]\nscheme = "slate"\nprimary = "{}"\naccent = "orange"\n'
    )
    project = tmp_path / "zensical.toml"
    project.write_text('[project]\nsite_name = "Demo"\n\n' + palette.format(primary))

    for _ in range(2):
        update_devenv.merge_config(_ROOT, tmp_path, ["docs"], _zensical_merge())
        assert palette.format(expected) in project.read_text()


# ---------------------------------------------------------------------------
# package.json
# ---------------------------------------------------------------------------


def _removed_node_packages() -> list[str]:
    return read_lines(_ROOT / "remove_node_packages.txt")


def _package(*, plugins: list[str], overrides: list[dict]) -> dict:
    return {
        "name": "demo",
        "devDependencies": {"prettier": "^3.0.0"},
        "prettier": {"plugins": plugins, "overrides": overrides},
    }


def test_package_remove_values_drops_only_whole_matches() -> None:
    """A retired object goes only when every field matches."""
    near_miss = {"files": ["**/*Dockerfile"], "options": {"parser": "babel"}}
    data = _package(
        plugins=["prettier-plugin-toml", _SH_PLUGIN],
        overrides=[_XSD_OVERRIDE, _SH_OVERRIDE, near_miss],
    )
    retired = {
        "prettier": {"plugins": [_SH_PLUGIN], "overrides": [_SH_OVERRIDE]},
        "missing": {"key": ["x"]},
    }

    merge_package_json.remove_values(data, retired)

    assert data["prettier"] == {
        "plugins": ["prettier-plugin-toml"],
        "overrides": [_XSD_OVERRIDE, near_miss],
    }


def test_package_remove_retires_prettier_plugin_sh() -> None:
    """
    prettier-plugin-sh is no longer installed and fights shfmt.

    Retire its plugin entry and the Dockerfile override that needs its parser.
    """
    retired = json.loads(_PACKAGE_REMOVE.read_text())
    assert _SH_PLUGIN in retired["prettier"]["plugins"]
    assert _SH_OVERRIDE in retired["prettier"]["overrides"]
    assert _SH_PLUGIN in _removed_node_packages()


def test_package_remove_values_keeps_what_defaults_still_hold() -> None:
    """An array value another feature's template ships stays; the rest go."""
    data = _package(
        plugins=["moved", _SH_PLUGIN], overrides=[_XSD_OVERRIDE, _SH_OVERRIDE]
    )
    retired = {
        "prettier": {
            "plugins": ["moved", _SH_PLUGIN],
            "overrides": [_XSD_OVERRIDE, _SH_OVERRIDE],
        }
    }
    defaults = {"prettier": {"plugins": ["moved"], "overrides": [_XSD_OVERRIDE]}}

    merge_package_json.remove_values(data, retired, defaults)

    assert data["prettier"] == {"plugins": ["moved"], "overrides": [_XSD_OVERRIDE]}


def test_package_remove_values_retires_script_step() -> None:
    """A retired command leaves its script's && chain; the other steps stay."""
    data = {"scripts": {"lint": "a && b && c", "fix": "a && c"}}
    retired = {"scripts": {"lint": ["b"], "missing": ["b"]}}

    merge_package_json.remove_values(data, retired)

    assert data == {"scripts": {"lint": "a && c", "fix": "a && c"}}


def test_package_remove_values_swaps_script_step_in_place() -> None:
    """A swapped command keeps its place; the merge's appended copy goes."""
    data = {"scripts": {"lint": "b && a && c && b && new", "fix": "new && b"}}
    retired = {"scripts": {"lint": {"a": "new"}, "fix": {"a": "new"}}}

    merge_package_json.remove_values(data, retired)

    assert data == {"scripts": {"lint": "b && new && c && b", "fix": "new && b"}}


def test_package_remove_values_prunes_emptied_containers() -> None:
    """
    A config key emptied by retirement goes; one with a survivor stays.

    Only keys on a retired path are pruned, so an intentionally empty array
    elsewhere is untouched.
    """
    retired = {"remarkConfig": {"plugins": ["gfm", "preset-prettier"]}}
    emptied = {
        "remarkConfig": {"plugins": ["gfm", "preset-prettier"]},
        "files": [],
    }
    survivor = {"remarkConfig": {"plugins": ["gfm"], "settings": {"bullet": "-"}}}

    merge_package_json.remove_values(emptied, retired)
    merge_package_json.remove_values(survivor, retired)

    assert emptied == {"files": []}
    assert survivor == {"remarkConfig": {"settings": {"bullet": "-"}}}


def test_package_remove_retires_remark() -> None:
    """@eslint/markdown replaced remark; retire its config, script and packages."""
    retired = json.loads(_PACKAGE_REMOVE.read_text())
    assert retired["remarkConfig"]["plugins"] == [
        "gfm",
        "lint",
        "preset-lint-consistent",
        "preset-lint-markdown-style-guide",
        "preset-lint-recommended",
        "preset-prettier",
        "lint-no-duplicate-headings-in-section",
        ["lint-no-duplicate-headings", False],
    ]
    assert retired["scripts"]["lint"] == ["bin/remark-for-claude.sh"]
    removed_packages = set(_removed_node_packages())
    assert {
        "eslint-plugin-mdx",
        "remark-cli",
        "remark-gfm",
        "remark-preset-lint-consistent",
        "remark-preset-lint-markdown-style-guide",
        "remark-preset-lint-recommended",
        "remark-preset-prettier",
    } <= removed_packages


def test_package_remove_retires_remark_leftovers() -> None:
    """
    A child's own remark rules go too; the whole remarkConfig vanishes.

    markdown/no-duplicate-headings with checkSiblingsOnly does their job now.
    Left behind, the config still turns on remark-language-server in editors,
    and its formatting escapes the bracket of every GitHub alert marker.
    """
    data = {
        "remarkConfig": {
            "plugins": [
                "lint-no-duplicate-headings-in-section",
                ["lint-no-duplicate-headings", False],
            ]
        }
    }
    package = "remark-lint-no-duplicate-headings-in-section"
    remove_packages = _ROOT / "remove_node_packages.txt"

    merge_package_json.remove_values(data, json.loads(_PACKAGE_REMOVE.read_text()))

    assert data == {}
    assert package in read_lines(remove_packages, parse_version("0.4.1"))
    assert package not in read_lines(remove_packages, parse_version("0.4.2"))


def test_package_remove_retires_browserslist() -> None:
    """
    .browserslistrc replaces the package.json key, which must go with it.

    browserslist throws when one directory has both. A query the project added
    itself stays, so that error shows it instead of the update dropping it.
    """
    retired = json.loads(_PACKAGE_REMOVE.read_text())
    old = ["> 1%", "Firefox ESR", "last 2 versions", "not dead", "not op_mini all"]
    shipped = {"name": "demo", "browserslist": [*old]}
    customised = {"name": "demo", "browserslist": [*old, "Safari >= 15"]}

    merge_package_json.remove_values(shipped, retired)
    merge_package_json.remove_values(customised, retired)

    assert shipped == {"name": "demo"}
    assert customised == {"name": "demo", "browserslist": ["Safari >= 15"]}
    assert "browserslist" not in json.loads(_PACKAGE_TEMPLATE.read_text())


def test_template_ships_no_removed_package() -> None:
    """A template that still listed a retired package would reinstall it."""
    removed_packages = set(_removed_node_packages())
    for template in (_PACKAGE_TEMPLATE, _PACKAGE_INIT_TEMPLATE):
        dev_dependencies = json.loads(template.read_text()).get("devDependencies", {})
        assert not removed_packages & dev_dependencies.keys(), template


def test_merge_package_json_cli_remove_values(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """--remove-values applies package.remove.json after the merge."""
    project = tmp_path / "package.json"
    project.write_text(
        json.dumps(
            _package(
                plugins=[_SH_PLUGIN, "prettier-plugin-toml"],
                overrides=[_SH_OVERRIDE, _XSD_OVERRIDE],
            )
        )
    )
    argv = ["merge_package_json.py", str(_PACKAGE_TEMPLATE), str(project)]
    argv += ["-o", str(project)]
    argv += ["--remove", str(_ROOT / "remove_node_packages.txt")]
    argv += ["--remove-values", str(_PACKAGE_REMOVE)]
    monkeypatch.setattr(sys, "argv", argv)

    merge_package_json.main()

    prettier = json.loads(project.read_text())["prettier"]
    assert _SH_PLUGIN not in prettier["plugins"]
    assert "prettier-plugin-toml" in prettier["plugins"]
    assert _SH_OVERRIDE not in prettier["overrides"]
    assert _XSD_OVERRIDE in prettier["overrides"]


def test_merge_package_json_cli_remove_reaches_every_dependency_section(
    tmp_path: Path,
) -> None:
    """
    --remove drops retired packages from sections the template lacks too.

    A section the retirement empties goes; the project's own packages stay.
    """
    project = tmp_path / "package.json"
    project.write_text(
        json.dumps(
            {
                "dependencies": {"remark-cli": "^12.0.0", "left-pad": "^1.3.0"},
                "devDependencies": {"remark-gfm": "^4.0.0", "prettier": "^3.0.0"},
                "optionalDependencies": {"remark-preset-prettier": "^2.0.0"},
                "peerDependencies": {"eslint-plugin-mdx": "^3.0.0", "react": "^18.0.0"},
                "bundledDependencies": ["left-pad", "remark-cli"],
            }
        )
    )
    argv = [str(_PACKAGE_TEMPLATE), str(project), "-o", str(project)]
    argv += ["--remove", str(_ROOT / "remove_node_packages.txt")]

    merge_package_json.main(argv)

    merged = json.loads(project.read_text())
    assert merged["dependencies"] == {"left-pad": "^1.3.0"}
    assert "remark-gfm" not in merged["devDependencies"]
    assert "prettier" in merged["devDependencies"]
    assert "optionalDependencies" not in merged
    assert merged["peerDependencies"] == {"react": "^18.0.0"}
    assert merged["bundledDependencies"] == ["left-pad"]


def test_merge_package_json_cli_retires_a_script_step_the_project_moved(
    tmp_path: Path,
) -> None:
    """A retired step goes wherever the project put it; its own steps stay."""
    project = tmp_path / "package.json"
    lint = "bin/remark-for-claude.sh && tsc --noEmit && eslint_d --cache ."
    project.write_text(json.dumps({"scripts": {"lint": lint}}))
    argv = [str(_PACKAGE_TEMPLATE), str(project), "-o", str(project)]
    argv += ["--remove-values", str(_PACKAGE_REMOVE)]

    merge_package_json.main(argv)

    scripts = json.loads(project.read_text())["scripts"]
    assert scripts["lint"] == "tsc --noEmit && eslint_d --cache . && prettier --check ."


@pytest.mark.parametrize(
    ("project_scripts", "expected"),
    [
        (
            None,
            {
                "fix": "eslint_d --cache --fix . && prettier --write .",
                "lint": "eslint_d --cache . && prettier --check .",
            },
        ),
        (
            {
                "fix": f"{_FRONTEND_ESLINT} --fix . && prettier --write . && nginx.sh",
                "lint": f"tsc --noEmit && {_FRONTEND_ESLINT} . && prettier --check .",
            },
            {
                "fix": "eslint_d --cache --fix . && prettier --write . && nginx.sh",
                "lint": "tsc --noEmit && eslint_d --cache . && prettier --check .",
            },
        ),
    ],
    ids=["new", "existing"],
)
def test_root_eslint_stops_skipping_frontend(
    tmp_path: Path, project_scripts: dict[str, str] | None, expected: dict[str, str]
) -> None:
    """The pattern that 0.2.11 to 0.10.0 passed goes, and eslint keeps its place."""
    project = tmp_path / "package.json"
    argv = [str(_PACKAGE_TEMPLATE), str(_FRONTEND_PACKAGE_TEMPLATE)]
    if project_scripts:
        project.write_text(json.dumps({"scripts": project_scripts}))
        argv.append(str(project))
    argv += ["-o", str(project)]
    argv += ["--remove-values", str(_PACKAGE_REMOVE)]
    argv += ["--remove-values", str(_FRONTEND_PACKAGE_REMOVE)]

    merge_package_json.main(argv)

    assert json.loads(project.read_text())["scripts"] == expected


@pytest.mark.parametrize(
    "remove",
    sorted((_ROOT / "merge").glob("*/package.remove.json")),
    ids=lambda path: path.parent.name,
)
def test_package_template_ships_no_retired_value(remove: Path) -> None:
    """A template must not reintroduce what its package.remove.json retires."""
    template = json.loads(remove.with_name("package.json").read_text())
    before = json.dumps(template)

    merge_package_json.remove_values(template, json.loads(remove.read_text()))

    assert json.dumps(template) == before


# ---------------------------------------------------------------------------
# .readthedocs.yaml
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("pin", "expected"),
    [("ubuntu-24.04", "ubuntu-lts-latest"), ("ubuntu-22.04", "ubuntu-22.04")],
)
def test_readthedocs_os_moves_to_the_lts_alias(
    tmp_path: Path, pin: str, expected: str
) -> None:
    """The old template pin gives way to ubuntu-lts-latest; a child's own stays."""
    project = tmp_path / ".readthedocs.yaml"
    project.write_text(f'version: 2\nbuild:\n  os: {pin}\n  tools:\n    python: "3"\n')
    argv = [str(_READTHEDOCS_TEMPLATE), str(project), "-o", str(project)]

    merge_yaml.main([*argv, "--remove-values", str(_READTHEDOCS_REMOVE)])

    assert project.read_text().startswith(f"version: 2\nbuild:\n  os: {expected}\n")


def test_readthedocs_drops_the_mkdocs_build(tmp_path: Path) -> None:
    """
    The 0.2 template's mkdocs builder and requirements install both go.

    Emptied by the retirement, `python:` goes too, which leaves the template.
    """
    project = tmp_path / ".readthedocs.yaml"
    project.write_text("""\
version: 2
build:
  os: ubuntu-lts-latest
  tools:
    python: "3"
python:
  install:
    - requirements: docs/requirements.txt
mkdocs:
  configuration: mkdocs.yml
""")
    argv = [str(_READTHEDOCS_TEMPLATE), str(project), "-o", str(project)]

    merge_yaml.main([*argv, "--remove-values", str(_READTHEDOCS_REMOVE)])

    assert project.read_text() == _READTHEDOCS_TEMPLATE.read_text()


def test_readthedocs_template_ships_no_retired_value() -> None:
    """The template must not reintroduce what .readthedocs.remove.yaml retires."""
    template = merge_yaml.load_yaml_file(_READTHEDOCS_TEMPLATE)
    before = merge_yaml.dump_yaml(template)

    merge_yaml.remove_values(template, merge_yaml.load_yaml_file(_READTHEDOCS_REMOVE))

    assert merge_yaml.dump_yaml(template) == before


# ---------------------------------------------------------------------------
# Files
# ---------------------------------------------------------------------------


def _removed_files() -> set[str]:
    return set(read_lines(_ROOT / "remove_files.txt"))


def test_mkdocs_files_are_retired_since_0_3_0() -> None:
    """Zensical replaced them; a project stamped 0.3.0 may have its own again."""
    mkdocs = {"mkdocs.yml", "docs/requirements.txt", "docs/style.css"}
    remove_files = _ROOT / "remove_files.txt"

    assert mkdocs <= set(read_lines(remove_files, parse_version("0.2.11")))
    assert not mkdocs & set(read_lines(remove_files, parse_version("0.3.0")))


def test_old_gate_script_is_retired() -> None:
    """bin/ci-reuse-dist.sh replaced it; child repos delete their copy."""
    assert "bin/ci-download-dist-if-identical.sh" in _removed_files()
    assert (_ROOT / "copy" / "ci" / "bin" / "ci-reuse-dist.sh").is_file()


# Files that moved to another feature, and the version that moved them: from
# python to ci, and from node_root to web. Retiring them is the only way to take
# them from a project without the new feature whose copy is older than devenv's,
# which delete_disabled_files leaves; update_devenv deletes before it copies, so
# a project with the feature gets them straight back. The 0.9.1 entries did not
# move then: projects without their feature still held copies from before
# delete_disabled_files existed.
_MOVED_FILES = {
    "bin/release-tag.sh": ("ci", "0.6.1"),
    "bin/release_info.py": ("ci", "0.6.1"),
    "bin/release_discord.py": ("ci", "0.6.1"),
    ".browserslistrc": ("web", "0.9.0"),
    "cfg/browser-floor.js": ("web", "0.9.0"),
    "bin/prettier-nginx.sh": ("web", "0.9.1"),
    "cfg/django.mk": ("django", "0.9.1"),
    "cfg/frontend.mk": ("frontend", "0.9.1"),
}


def _copied() -> dict[str, set[str]]:
    """Map each path that copy/ ships into a project to the features shipping it."""
    copied: dict[str, set[str]] = {}
    for path in (_ROOT / "copy").glob("*/**/*"):
        if path.is_file():
            feature = _ROOT / "copy" / path.relative_to(_ROOT / "copy").parts[0]
            copied.setdefault(str(path.relative_to(feature)), set()).add(feature.name)
    return copied


def test_no_copied_file_is_also_removed() -> None:
    """
    update_devenv deletes before it copies, so a file in both never goes.

    Only a file that moved to another feature may be both, retired from every
    project stamped before the move and shipped by its new feature alone.
    """
    copied = _copied()
    lines = (_ROOT / "remove_files.txt").read_text().splitlines()

    assert copied.keys() & _removed_files() == _MOVED_FILES.keys()
    for name, (feature, version) in _MOVED_FILES.items():
        since = [line for line in lines[: lines.index(name)] if "# since " in line]
        assert copied[name] == {feature}, name
        assert since[-1] == f"# since {version}", name


# ---------------------------------------------------------------------------
# Retirement siblings
# ---------------------------------------------------------------------------


def test_every_remove_file_pairs_with_a_template() -> None:
    """A .remove file without its template would never be applied."""
    removes = sorted((_ROOT / "merge").glob("*/*.remove.*"))
    assert removes
    for remove in removes:
        stem, ext = remove.name.split(".remove", 1)
        assert (remove.parent / f"{stem}{ext}").is_file(), remove


def test_update_passes_each_templates_sibling(tmp_path: Path) -> None:
    """update-devenv retires through the sibling of every template it merges."""
    calls: list[list[str]] = []

    def merger(argv: Sequence[str]) -> None:
        calls.append(list(argv))

    merge = update_devenv.ConfigMerge(
        "python", merger, "pyproject-template.toml", "pyproject.toml"
    )

    update_devenv.merge_config(_ROOT, tmp_path, ["python", "django"], merge)

    (argv,) = calls
    assert argv[argv.index("--remove-values") + 1] == str(_PYPROJECT_REMOVE)
