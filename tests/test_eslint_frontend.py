"""The TypeScript preset that the frontend feature ships, linting real files."""

lazy from pathlib import Path

import pytest

from tests.eslint_project import (
    ERROR,
    OFF,
    lint,
    make_project,
    needs_eslint,
    resolved,
    severities,
)

_CONFIG = """\
import baseConfig from "./cfg/eslint.config.base.js";
import frontendConfig from "./cfg/eslint.config.frontend.js";
import webConfig from "./cfg/eslint.config.web.js";

export default [...baseConfig, ...webConfig, ...frontendConfig];
"""

_CLEAN = """\
export interface Row {
  id: number;
  label: string | undefined;
}

export function labels(rows: Row[]): string[] {
  return rows.map((row) => row.label ?? String(row.id));
}
"""
# One edit to the clean module per preset, and the rule that reports it.
_VIOLATIONS = {
    "js": ("return rows.map(", "return [1].concat(rows).map("),
    "web": ("  return rows", "  document.body.innerHTML = rows;\n  return rows"),
    "typescript": ("rows: Row[]", "rows: any"),
}
_RULES = {
    "js": "unicorn/prefer-spread",
    "web": "no-unsanitized/property",
    "typescript": "@typescript-eslint/no-explicit-any",
}

pytestmark = needs_eslint


@pytest.fixture
def child(tmp_path: Path) -> Path:
    """Return a project with the frontend feature's config, and no vue."""
    return make_project(tmp_path, ("node_root", "frontend"), _CONFIG)


def test_a_clean_module_passes(child: Path) -> None:
    """Types parse, and tsc is trusted with the imports and the globals."""
    source = child / "frontend" / "src"
    (source / "rows.ts").write_text(_CLEAN)
    (source / "main.ts").write_text(
        'import { labels } from "@/rows";\n\nexport const first = labels([NOWHERE]);\n'
    )

    assert lint(child) == {"main.ts": set(), "rows.ts": set()}


@pytest.mark.parametrize("preset", _VIOLATIONS)
def test_each_preset_lints_typescript(child: Path, preset: str) -> None:
    """A .ts file gets the JavaScript, browser and typescript-eslint rules."""
    old, new = _VIOLATIONS[preset]
    assert _CLEAN.count(old) == 1
    (child / "frontend" / "src" / "rows.ts").write_text(_CLEAN.replace(old, new))

    assert _RULES[preset] in lint(child)["rows.ts"]


def test_generated_api_types_are_not_linted(child: Path) -> None:
    """The file the api_types feature writes; the modules beside it still are."""
    bad = _CLEAN.replace("rows: Row[]", "rows: any")
    for name in ("api-schema.ts", "rows.ts"):
        (child / "frontend" / "src" / name).write_text(bad)

    assert lint(child).keys() == {"rows.ts"}


def test_javascript_keeps_its_parser_and_rules(child: Path) -> None:
    """Only .ts files change, so a project can convert one file at a time."""
    typescript = resolved(child, "frontend/src/rows.ts")
    assert typescript["languageOptions"]["parser"].startswith("typescript-eslint/")
    assert typescript["rules"]["no-undef"][0] == OFF

    javascript = resolved(child, "frontend/src/rows.js")
    assert "typescript" not in javascript["languageOptions"].get("parser", "")
    assert javascript["rules"]["no-undef"][0] == ERROR
    # eslint-config-prettier lists typescript-eslint's old layout rules as off.
    assert not [
        name
        for name, (severity, *_) in javascript["rules"].items()
        if name.startswith("@typescript-eslint/") and severity != OFF
    ]


def test_no_rule_needs_type_information(child: Path) -> None:
    """Those build a TypeScript program, which eslint_d would hold."""
    parser_options = resolved(child, "frontend/src/rows.ts")["languageOptions"].get(
        "parserOptions", {}
    )
    assert not {"project", "projectService"} & parser_options.keys()
    assert "@typescript-eslint/no-floating-promises" not in severities(
        child, "frontend/src/rows.ts"
    )


def test_tsconfig_may_hold_comments(child: Path) -> None:
    """Other JSON may not."""
    text = '{\n  // A comment.\n  "files": []\n}\n'
    (child / "frontend" / "tsconfig.node.json").write_text(text)
    (child / "frontend" / "other.json").write_text(text)

    assert lint(child) == {"other.json": {None}, "tsconfig.node.json": set()}
