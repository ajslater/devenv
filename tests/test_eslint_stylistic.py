"""
The @stylistic rules that the shipped ESLint configs leave on.

configs.all turns on every rule @stylistic/eslint-plugin ships, and
eslint-config-prettier turns off the ones Prettier owns, but only those it
knows. A rule from a newer @stylistic release stays on, and when it fights
Prettier, `make fix` cannot clear it and `make lint` fails in every node_root
project. Pinning the set makes the bump that adds such a rule fail here first.

The rules only understand JavaScript. On a Markdown file 6.1.0's
multiline-comment-style calls a SourceCode method that @eslint/markdown lacks
and crashes ESLint, so no other language may get them. The scripts in HTML
files do, but only from web's config: node_root's does not lint HTML.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_CFG_DIRS = (_ROOT / "copy" / "node_root" / "cfg", _ROOT / "copy" / "web" / "cfg")
_RC = _ROOT / "copy" / "web" / ".browserslistrc"
_NODE_MODULES = _ROOT / "node_modules"
_ESLINT = _NODE_MODULES / "eslint" / "bin" / "eslint.js"
_NODE = shutil.which("node") or ""
_OFF = (0, "off")
_BASE = """\
export { default } from "./cfg/eslint.config.base.js";
"""
_WEB = """\
import baseConfig from "./cfg/eslint.config.base.js";
import webConfig from "./cfg/eslint.config.web.js";

export default [...baseConfig, ...webConfig];
"""

# Each survives eslint-config-prettier and agrees with Prettier.
_KEPT = frozenset(
    (
        "@stylistic/lines-between-class-members",
        "@stylistic/padding-line-between-statements",
        "@stylistic/spaced-comment",
    )
)

pytestmark = pytest.mark.skipif(
    not (_NODE and _ESLINT.is_file()), reason="needs node and bun install"
)


@pytest.fixture
def child(tmp_path: Path) -> Path:
    """Return a project with the shipped configs, where they import each other."""
    (tmp_path / "cfg").mkdir()
    for cfg_dir in _CFG_DIRS:
        for config in cfg_dir.glob("*.js"):
            config.copy(tmp_path / "cfg" / config.name)
    _RC.copy(tmp_path / _RC.name)
    (tmp_path / "node_modules").symlink_to(_NODE_MODULES)
    (tmp_path / "package.json").write_text('{ "type": "module" }\n')
    return tmp_path


def _severity(entry: int | str | list) -> int | str:
    return entry[0] if isinstance(entry, list) else entry


def _print_config(child: Path, config: str, probe: str) -> str:
    """Return what ESLint resolves for probe with config as eslint.config.js."""
    (child / "eslint.config.js").write_text(config)
    result = subprocess.run(  # noqa: S603
        [_NODE, str(_ESLINT), "--print-config", probe],
        check=True,
        capture_output=True,
        cwd=child,
        text=True,
    )
    return result.stdout


def _enabled_stylistic(child: Path, config: str, probe: str) -> set[str]:
    """Return the @stylistic rules config turns on for probe."""
    rules = json.loads(_print_config(child, config, probe))["rules"]
    return {
        name
        for name, entry in rules.items()
        if name.startswith("@stylistic/") and _severity(entry) not in _OFF
    }


@pytest.mark.parametrize("config", [_BASE, _WEB], ids=["base", "web"])
def test_only_the_kept_stylistic_rules_are_on(child: Path, config: str) -> None:
    """A @stylistic rule that joins or leaves the enabled set fails here."""
    assert _enabled_stylistic(child, config, "probe.js") == _KEPT, (
        "Turn a rule that fights Prettier off in the base config's"
        " devenv/prettier-owns-stylistic block; add one that agrees to _KEPT."
    )


@pytest.mark.parametrize(
    "probe", ["probe.md", "probe.json", "probe.yaml", "probe.toml"]
)
def test_no_stylistic_rules_outside_javascript(child: Path, probe: str) -> None:
    """The stylistic blocks' files keep @stylistic off other languages."""
    assert not _enabled_stylistic(child, _WEB, probe)


def test_web_config_lints_the_scripts_in_html(child: Path) -> None:
    """HTML gets the same kept rules, plus one that only JavaScript turns off."""
    assert _enabled_stylistic(child, _WEB, "probe.html") == {
        *_KEPT,
        "@stylistic/multiline-comment-style",
    }


def test_base_config_leaves_html_alone(child: Path) -> None:
    """A project without web gets no HTML lint, so it needs no HTML plugin."""
    assert _print_config(child, _BASE, "probe.html").strip() == "undefined"
