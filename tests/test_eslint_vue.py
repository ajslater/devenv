"""
The Vue preset that the vue feature ships, linting real files.

devenv has no frontend/ and cannot enable vue, so the plugins these tests load
are its own devDependencies.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_COPY = _ROOT / "copy"
_NODE_MODULES = _ROOT / "node_modules"
_ESLINT = _NODE_MODULES / "eslint" / "bin" / "eslint.js"
_NODE = shutil.which("node") or ""
_WARNING = 1
_ERROR = 2
_OFF = 0

_CONFIG = """\
import baseConfig from "./cfg/eslint.config.base.js";
import vueConfig from "./cfg/eslint.config.vue.js";
import webConfig from "./cfg/eslint.config.web.js";

export default [...baseConfig, ...webConfig, ...vueConfig];
"""
# A project that layers a TypeScript block of its own on the preset's parts.
_TYPESCRIPT_CONFIG = """\
import { defineConfig } from "eslint/config";

import baseConfig, {
  JS_PRESETS,
  PRETTIER_LAST,
} from "./cfg/eslint.config.base.js";
import vueConfig, { VUE_FILES, VUE_PRESETS } from "./cfg/eslint.config.vue.js";
import webConfig, { WEB_JS_PRESETS } from "./cfg/eslint.config.web.js";

// Like typescript-eslint's presets, it sets a parser for every file.
const typescript = {
  languageOptions: {
    parser: {
      meta: { name: "typescript" },
      parse() {
        throw new Error("Vue's parser lost");
      },
    },
  },
};

export default defineConfig([
  ...baseConfig,
  ...webConfig,
  ...vueConfig,
  {
    extends: [...JS_PRESETS, ...WEB_JS_PRESETS, typescript, ...VUE_PRESETS],
    files: ["**/*.ts", ...VUE_FILES],
  },
  ...PRETTIER_LAST,
]);
"""
_IDIOMS = (
    "perfectionist/sort-objects",
    "unicorn/name-replacements",
    "unicorn/no-this-outside-of-class",
)

_SCRIPT_SETUP_RULES = (
    "unicorn/no-top-level-assignment-in-function",
    "unicorn/prefer-top-level-await",
)
# As a module, a function sets top-level state and an async call is not awaited.
_SETUP_SCRIPT = """\
let timer;

function schedule(callback) {
  timer = setTimeout(callback, 1000);
}

async function load() {
  const response = await fetch("/rows");
  return response.json();
}

schedule(() => clearTimeout(timer));
load();
"""
_SETUP_COMPONENT = f"""\
<script setup>
{_SETUP_SCRIPT}</script>

<template>
  <button type="button" @click="load">Reload</button>
</template>
"""

_CLEAN = """\
<script>
export default {
  name: "ItemList",
  props: { items: { required: true, type: Array } },
  data() {
    return { chosen: undefined };
  },
  computed: {
    sorted() {
      return [...this.items, this.chosen];
    },
  },
};
</script>

<template>
  <ul class="list">
    <li v-for="item in sorted" :key="item">{{ item }}</li>
  </ul>
</template>

<style scoped lang="scss">
.list {
  // A comment that only SCSS has.
  li {
    color: red;
  }
}
</style>
"""
# One edit to the clean component per layer, and the rule that reports it.
_VIOLATIONS = {
    "js": ("[...this.items, this.chosen]", "[1].concat(this.items)"),
    "web": (
        "return [...this.items, this.chosen]",
        "this.$el.innerHTML = this.items;\n      return this.items",
    ),
    "vue": (' :key="item"', ""),
    "scoped-css": (".list {", ".gone {"),
}
_RULES = {
    "js": "unicorn/prefer-spread",
    "web": "no-unsanitized/property",
    "vue": "vue/require-v-for-key",
    "scoped-css": "vue-scoped-css/no-unused-selector",
}

pytestmark = pytest.mark.skipif(
    not (_NODE and _ESLINT.is_file()), reason="needs node and bun install"
)


@pytest.fixture
def child(tmp_path: Path) -> Path:
    """Return a project with the vue feature's files and a config that uses them."""
    project = tmp_path / "project"
    (_COPY / "web").copy(project)
    for feature, name in (("node_root", "base"), ("vue", "vue")):
        config = _COPY / feature / "cfg" / f"eslint.config.{name}.js"
        config.copy_into(project / "cfg")
    (project / "node_modules").symlink_to(_NODE_MODULES)
    (project / "package.json").write_text('{ "type": "module" }\n')
    (project / "eslint.config.js").write_text(_CONFIG)
    (project / "frontend" / "src").mkdir(parents=True)
    return project


def _eslint(child: Path, *args: str) -> str:
    result = subprocess.run(  # noqa: S603
        [_NODE, str(_ESLINT), *args],
        check=False,
        capture_output=True,
        cwd=child,
        text=True,
    )
    assert not result.stderr
    return result.stdout


def _lint(child: Path, path: str = ".") -> dict[str, set[str]]:
    """Lint path and return the rules reported in each file under frontend/."""
    return {
        Path(result["filePath"]).name: {m["ruleId"] for m in result["messages"]}
        for result in json.loads(_eslint(child, "--format", "json", path))
        if "frontend" in Path(result["filePath"]).parts
    }


def _resolved(child: Path, probe: str) -> dict:
    return json.loads(_eslint(child, "--print-config", probe))


def _severities(child: Path, probe: str) -> dict[str, int]:
    """Return the severity of every rule that ESLint resolves for probe."""
    rules = _resolved(child, probe)["rules"]
    return {name: entry[0] for name, entry in rules.items()}


def test_a_clean_component_passes(child: Path) -> None:
    """Options API code, unsorted keys and SCSS report nothing."""
    (child / "frontend" / "src" / "item-list.vue").write_text(_CLEAN)

    assert _lint(child) == {"item-list.vue": set()}


@pytest.mark.parametrize("layer", _VIOLATIONS)
def test_each_layer_lints_components(child: Path, layer: str) -> None:
    """A component gets the JavaScript, browser, Vue and scoped CSS rules."""
    old, new = _VIOLATIONS[layer]
    assert _CLEAN.count(old) == 1
    (child / "frontend" / "src" / "item-list.vue").write_text(_CLEAN.replace(old, new))

    assert _RULES[layer] in _lint(child)["item-list.vue"]


def test_idioms_apply_to_the_frontend_only(child: Path) -> None:
    """Stores and mixins beside the components get them; root scripts do not."""
    for probe in ("frontend/src/item-list.vue", "frontend/src/store.js"):
        severities = _severities(child, probe)
        assert {severities[rule] for rule in _IDIOMS} == {_OFF}, probe
    severities = _severities(child, "scripts/build.js")
    assert _OFF not in {severities[rule] for rule in _IDIOMS}


def test_script_setup_is_not_read_as_a_module(child: Path) -> None:
    """The same code reports both rules as a module and neither in a component."""
    source = child / "frontend" / "src"
    (source / "row-loader.js").write_text(_SETUP_SCRIPT)
    (source / "row-loader.vue").write_text(_SETUP_COMPONENT)

    found = _lint(child)

    assert set(_SCRIPT_SETUP_RULES) <= found["row-loader.js"]
    assert not set(_SCRIPT_SETUP_RULES) & found["row-loader.vue"]


def test_script_setup_rules_stay_on_outside_components(child: Path) -> None:
    """A project's TypeScript block extends the presets onto .ts files too."""
    (child / "eslint.config.js").write_text(_TYPESCRIPT_CONFIG)

    severities = _severities(child, "frontend/src/item-list.vue")
    assert {severities[rule] for rule in _SCRIPT_SETUP_RULES} == {_OFF}
    for probe in ("frontend/src/api.ts", "frontend/src/store.js"):
        severities = _severities(child, probe)
        assert _OFF not in {severities[rule] for rule in _SCRIPT_SETUP_RULES}, probe


def test_components_lint_as_the_newest_javascript(child: Path) -> None:
    """import-x's preset asks for ES2018; `.js` files and components get latest."""
    versions = {
        _resolved(child, f"frontend/src/{name}")["languageOptions"]["ecmaVersion"]
        for name in ("item-list.vue", "store.js")
    }
    assert len(versions) == 1
    assert versions != {2018}


def test_prettier_owns_template_layout(child: Path) -> None:
    """Vue's layout rules stay off; its others stay on."""
    severities = _severities(child, "frontend/src/item-list.vue")

    assert severities["vue/html-indent"] == _OFF
    assert severities["vue/max-attributes-per-line"] == _OFF
    assert severities["vue/attributes-order"] == _WARNING
    assert severities["vue/require-v-for-key"] == _ERROR


def test_typescript_is_left_to_the_project(child: Path) -> None:
    """Without a TypeScript parser, a stray .ts file would fail to parse."""
    source = child / "frontend" / "src"
    (source / "item-list.vue").write_text(_CLEAN)
    (source / "env.d.ts").write_text("declare const VERSION: string;\n")

    assert _lint(child) == {"item-list.vue": set()}


def test_a_project_can_layer_typescript(child: Path) -> None:
    """Around a project's TypeScript presets, Vue's parser and idioms win."""
    (child / "eslint.config.js").write_text(_TYPESCRIPT_CONFIG)
    (child / "frontend" / "src" / "item-list.vue").write_text(_CLEAN)

    assert _lint(child) == {"item-list.vue": set()}

    for probe in ("frontend/src/api.ts", "frontend/src/item-list.vue"):
        severities = _severities(child, probe)
        assert severities["unicorn/prefer-spread"] == _ERROR, probe
        assert {severities[rule] for rule in _IDIOMS} == {_OFF}, probe
