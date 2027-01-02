"""add_features: feature resolution, Makefile includes and starter files."""

from pathlib import Path

import add_features
import pytest
from _makefiles import include_features, included_features

_ROOT = Path(__file__).resolve().parent.parent
_INIT_MAKEFILE = (_ROOT / "init" / "common" / "Makefile").read_text()


def _includes(text: str) -> list[str]:
    return [line for line in text.splitlines() if line.startswith("include ")]


def test_include_uncomments_in_place() -> None:
    """The starter's commented includes are switched on where they stand."""
    text = include_features(_INIT_MAKEFILE, ["docs", "ci", "python"])

    assert _includes(text) == [
        "include cfg/python.mk",
        "include cfg/ci.mk",
        "include cfg/docs.mk",
        "include cfg/common.mk",
        "include cfg/help.mk",
    ]


def test_starter_makefile_includes_only_common() -> None:
    """Every feature include but common's is commented out, so init can choose."""
    assert _includes(_INIT_MAKEFILE) == ["include cfg/common.mk", "include cfg/help.mk"]
    assert "# include cfg/python.mk" in _INIT_MAKEFILE
    assert "# include cfg/node_root.mk" in _INIT_MAKEFILE
    assert "# include cfg/web.mk" in _INIT_MAKEFILE
    assert "# include cfg/vue.mk" in _INIT_MAKEFILE
    assert "# include cfg/api_types.mk" in _INIT_MAKEFILE


def test_include_inserts_missing_lines_in_order() -> None:
    """A Makefile without a feature's line gets it between its neighbours."""
    makefile = "include cfg/codex.mk\ninclude cfg/python.mk\ninclude cfg/common.mk\n"

    text = include_features(makefile, ["django", "docs", "web", "common"])

    assert _includes(text) == [
        "include cfg/codex.mk",
        "include cfg/django.mk",
        "include cfg/python.mk",
        "include cfg/docs.mk",
        "include cfg/web.mk",
        "include cfg/common.mk",
        "include cfg/help.mk",
    ]


def test_include_is_idempotent() -> None:
    """Running it on its own output changes nothing."""
    once = include_features(_INIT_MAKEFILE, ["docker", "gha_std", "ci"])

    assert include_features(once, ["docker", "gha_std", "ci"]) == once


def test_include_never_removes_or_reorders() -> None:
    """Project order that differs from the canonical one is kept."""
    makefile = "include cfg/docker.mk\ninclude cfg/ci.mk\n"

    assert include_features(makefile, ["ci", "docker"]) == makefile


def test_included_features_ignores_comments(tmp_path: Path) -> None:
    """Only live includes count as enabled."""
    makefile = tmp_path / "Makefile"
    makefile.write_text(
        _INIT_MAKEFILE.replace("# include cfg/docker.mk", "include cfg/docker.mk")
    )

    assert included_features(makefile) == ["docker", "common"]


@pytest.fixture
def project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Return an empty project dir that is the current directory."""
    monkeypatch.delenv("DEVENV_SRC", raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def test_unmet_requirement_exits_before_copying(project: Path) -> None:
    """Django without python fails with one line naming the gap."""
    with pytest.raises(SystemExit, match="'django' requires 'python'"):
        add_features.add_features(["django"], init=False, convert=False)
    assert not any(project.iterdir())


def test_node_root_requires_node(project: Path) -> None:
    """node_root's package.json is installed by node's bun install."""
    with pytest.raises(SystemExit, match="'node_root' requires 'node'"):
        add_features.add_features(["node_root"], init=False, convert=False)
    assert not any(project.iterdir())


def test_web_requires_node_root(project: Path) -> None:
    """Web's ESLint config extends node_root's base config."""
    with pytest.raises(SystemExit, match="'web' requires 'node_root'"):
        add_features.add_features(["web", "node"], init=False, convert=False)
    assert not any(project.iterdir())


def test_vue_requires_frontend(project: Path) -> None:
    """Vue's ESLint config is for the components in frontend/."""
    with pytest.raises(SystemExit, match="'vue' requires 'frontend'"):
        add_features.add_features(
            ["vue", "web", "node", "node_root"], init=False, convert=False
        )
    assert not any(project.iterdir())


@pytest.mark.parametrize(
    ("others", "missing"),
    [(["python"], "frontend"), (["frontend", "web", "node", "node_root"], "python")],
)
def test_api_types_requires_both_sides(
    project: Path, others: list[str], missing: str
) -> None:
    """The schema comes from the Python backend, the types go into frontend/."""
    with pytest.raises(SystemExit, match=f"'api_types' requires '{missing}'"):
        add_features.add_features(["api_types", *others], init=False, convert=False)
    assert not any(project.iterdir())


def test_unknown_feature_exits(project: Path) -> None:
    """A typo is an error, not a silently ignored flag."""
    with pytest.raises(SystemExit, match="unknown feature 'rust'"):
        add_features.add_features(["rust"], init=True, convert=False)
    assert not any(project.iterdir())


def test_init_adds_defaults_and_requested(project: Path) -> None:
    """`init-project.sh python docs ci` ends with them included, plus common."""
    features = add_features.add_features(
        ["python", "docs", "ci"], init=True, convert=False
    )

    assert features == ["python", "ci", "docs", "common"]
    assert included_features(project / "Makefile") == features
    assert (project / "cfg" / "docs.mk").is_file()
    assert (project / "pyproject.toml").is_file()
    for name in ("package.json", "eslint.config.js", "eslint.config.init.js"):
        assert not (project / name).exists(), name


def test_init_without_defaults_sets_up_only_the_listed_features(
    project: Path,
) -> None:
    """`init-project.sh --no-defaults common docker` is a bash project."""
    features = add_features.add_features(
        ["docker", "common"], init=True, convert=False, defaults=False
    )

    assert features == ["docker", "common"]
    assert included_features(project / "Makefile") == features
    assert (project / "cfg" / "docker.mk").is_file()
    assert (project / "bin" / "sh-tools.sh").is_file()
    for name in ("pyproject.toml", "package.json", "eslint.config.js"):
        assert not (project / name).exists(), name


def test_docs_needs_no_python(project: Path) -> None:
    """A shell project adds docs and gets its makefile, none of python's files."""
    add_features.add_features([], init=True, convert=False)

    features = add_features.add_features(["docs"], init=False, convert=False)

    assert features == ["docs", "common"]
    assert included_features(project / "Makefile") == features
    assert (project / "cfg" / "docs.mk").is_file()
    for name in ("cfg/python.mk", "bin/lint-python.sh", "pyproject.toml"):
        assert not (project / name).exists(), name


def test_init_without_defaults_needs_common(project: Path) -> None:
    """Common holds update-devenv, so a project without it cannot update."""
    with pytest.raises(SystemExit, match="needs common"):
        add_features.add_features(["docker"], init=True, convert=False, defaults=False)
    assert not any(project.iterdir())


def test_init_keeps_existing_files(project: Path) -> None:
    """Starters never replace what the project already has."""
    (project / "README.md").write_text("# Mine\n")
    (project / "pyproject.toml").write_text('[project]\nname = "mine"\n')

    add_features.add_features([], init=True, convert=False)

    assert (project / "README.md").read_text() == "# Mine\n"
    assert (project / "pyproject.toml").read_text() == '[project]\nname = "mine"\n'


def test_add_keeps_what_the_makefile_includes(project: Path) -> None:
    """Adding docker to a project keeps its existing features."""
    add_features.add_features(["python", "node", "node_root"], init=True, convert=False)

    features = add_features.add_features(["docker"], init=False, convert=False)

    assert features == ["python", "docker", "node", "node_root", "common"]
    assert included_features(project / "Makefile") == features


def test_convert_keeps_old_files_once(project: Path) -> None:
    """The old Makefile survives as a reference, and a rerun keeps it."""
    (project / "Makefile").write_text("old:\n\techo old\n")
    (project / "eslint.config.js").write_text("export default [];\n")

    add_features.add_features([], init=False, convert=True)
    add_features.add_features([], init=False, convert=True)

    assert (project / "Makefile.orig.mk").read_text() == "old:\n\techo old\n"
    assert (project / "eslint.config.orig.js").read_text() == "export default [];\n"
    assert "include cfg/common.mk" in (project / "Makefile").read_text()
