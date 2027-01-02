"""
The Vue preset that the vue feature ships, linting real files.

devenv has no frontend/ and cannot enable vue, so the plugins these tests load
are its own devDependencies.
"""

lazy from pathlib import Path

import pytest

from tests.eslint_project import (
    ERROR,
    OFF,
    WARNING,
    lint,
    make_project,
    needs_eslint,
    resolved,
    severities,
)

_CONFIG = """\
import baseConfig from "./cfg/eslint.config.base.js";
import vueConfig from "./cfg/eslint.config.vue.js";
import webConfig from "./cfg/eslint.config.web.js";

export default [...baseConfig, ...webConfig, ...vueConfig];
"""
# A project whose typed-*.vue components are converted and the others not yet.
_MIXED_CONFIG = """\
import baseConfig from "./cfg/eslint.config.base.js";
import vueConfig, { typescriptComponents } from "./cfg/eslint.config.vue.js";
import webConfig from "./cfg/eslint.config.web.js";

export default [
  ...baseConfig,
  ...webConfig,
  ...vueConfig,
  ...typescriptComponents(["frontend/src/typed-*.vue"]),
];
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
    "vuetify": ("</ul>", "</ul>\n  <v-snackbar multi-line />"),
}
_RULES = {
    "js": "unicorn/prefer-spread",
    "web": "no-unsanitized/property",
    "vue": "vue/require-v-for-key",
    "scoped-css": "vue-scoped-css/no-unused-selector",
    "vuetify": "vuetify/no-deprecated-snackbar",
}

# Plain JavaScript that a rule of typescript-eslint's recommended preset
# reports, one line for each such rule, and an undefined name.
_JAVASCRIPT_BODY = """\
/// <reference path="./types.d.ts" />
// @ts-ignore
const list = new Array(1, 2);
const unused = require("./rows.js");

export default {
  name: "ItemList",
  created() {
    const self = this;
    self.ready && self.load(list);
    plantedUndefined();
  },
};
"""
_READS_JAVASCRIPT = {
    "@typescript-eslint/ban-ts-comment",
    "@typescript-eslint/no-array-constructor",
    "@typescript-eslint/no-require-imports",
    "@typescript-eslint/no-this-alias",
    "@typescript-eslint/no-unused-expressions",
    "@typescript-eslint/no-unused-vars",
    "@typescript-eslint/triple-slash-reference",
}
# Core rules that a TypeScript file does without.
_JAVASCRIPT_ONLY = {"no-undef", "no-unused-vars"}
_TYPED = """\
<script setup lang="ts">
import { labels } from "@/rows";

const props = defineProps<{ pick: (id: number) => void; rows: any[] }>();
const names = labels(props.rows);
</script>

<template>
  <button v-for="name in names" :key="name" type="button" @click="pick(1)">
    {{ (name as string).length }}
  </button>
</template>
"""
_ANY = "@typescript-eslint/no-explicit-any"

pytestmark = needs_eslint


@pytest.fixture
def child(tmp_path: Path) -> Path:
    """Return a project with the vue feature's files and a config that uses them."""
    return make_project(tmp_path, ("node_root", "frontend", "vue"), _CONFIG)


def test_a_clean_component_passes(child: Path) -> None:
    """Options API code, unsorted keys and SCSS report nothing."""
    (child / "frontend" / "src" / "item-list.vue").write_text(_CLEAN)

    assert lint(child) == {"item-list.vue": set()}


@pytest.mark.parametrize("layer", _VIOLATIONS)
def test_each_layer_lints_components(child: Path, layer: str) -> None:
    """A component gets the JavaScript, browser, Vue, CSS and Vuetify rules."""
    old, new = _VIOLATIONS[layer]
    assert _CLEAN.count(old) == 1
    (child / "frontend" / "src" / "item-list.vue").write_text(_CLEAN.replace(old, new))

    assert _RULES[layer] in lint(child)["item-list.vue"]


def test_a_class_of_its_own_may_be_named_like_a_color(child: Path) -> None:
    """Vuetify 2 had an `error` class; a component's own is not that one."""
    component = _CLEAN.replace('class="list"', 'class="error"').replace(
        ".list {", ".error {"
    )
    (child / "frontend" / "src" / "item-list.vue").write_text(component)

    assert lint(child) == {"item-list.vue": set()}


def test_idioms_apply_to_the_frontend_only(child: Path) -> None:
    """Stores and mixins beside the components get them; root scripts do not."""
    for probe in ("frontend/src/item-list.vue", "frontend/src/store.js"):
        found = severities(child, probe)
        assert {found[rule] for rule in _IDIOMS} == {OFF}, probe
    found = severities(child, "scripts/build.js")
    assert OFF not in {found[rule] for rule in _IDIOMS}


def test_script_setup_is_not_read_as_a_module(child: Path) -> None:
    """The same code reports both rules as a module and neither in a component."""
    source = child / "frontend" / "src"
    (source / "row-loader.js").write_text(_SETUP_SCRIPT)
    (source / "row-loader.vue").write_text(_SETUP_COMPONENT)

    found = lint(child)

    assert set(_SCRIPT_SETUP_RULES) <= found["row-loader.js"]
    assert not set(_SCRIPT_SETUP_RULES) & found["row-loader.vue"]


def test_script_setup_rules_stay_on_outside_components(child: Path) -> None:
    """The Vue presets reach .ts files too, where a module is a module."""
    found = severities(child, "frontend/src/item-list.vue")
    assert {found[rule] for rule in _SCRIPT_SETUP_RULES} == {OFF}
    for probe in ("frontend/src/api.ts", "frontend/src/store.js"):
        found = severities(child, probe)
        assert OFF not in {found[rule] for rule in _SCRIPT_SETUP_RULES}, probe


def test_components_lint_as_the_newest_javascript(child: Path) -> None:
    """import-x's preset asks for ES2018; `.js` files and components get latest."""
    versions = {
        resolved(child, f"frontend/src/{name}")["languageOptions"]["ecmaVersion"]
        for name in ("item-list.vue", "store.js")
    }
    assert len(versions) == 1
    assert versions != {2018}


def test_prettier_owns_template_layout(child: Path) -> None:
    """Vue's layout rules stay off; its others stay on."""
    found = severities(child, "frontend/src/item-list.vue")

    assert found["vue/html-indent"] == OFF
    assert found["vue/max-attributes-per-line"] == OFF
    assert found["vue/attributes-order"] == WARNING
    assert found["vue/require-v-for-key"] == ERROR


def _script(body: str, lang: str = "") -> str:
    return f"<script{lang}>\n{body}</script>\n\n<template>\n  <p>Hi</p>\n</template>\n"


def test_a_component_is_parsed_by_its_lang(child: Path) -> None:
    """TypeScript in a plain script is a syntax error, as it is for Vite."""
    source = child / "frontend" / "src"
    body = 'const size: number = 1;\n\nexport default { name: "ItemList", size };\n'
    (source / "plain-list.vue").write_text(_script(body))
    (source / "typed-list.vue").write_text(_script(body, ' lang="ts"'))

    assert lint(child) == {"plain-list.vue": {None}, "typed-list.vue": set()}


def test_javascript_and_typescript_components_lint_together(child: Path) -> None:
    """A JavaScript component gets no typescript-eslint report, whatever it holds."""
    source = child / "frontend" / "src"
    (source / "plain-list.vue").write_text(_script(_JAVASCRIPT_BODY))
    (source / "typed-list.vue").write_text(_TYPED)
    (source / "rows.ts").write_text("export const first = (rows: any) => rows;\n")

    found = lint(child)

    plain = found["plain-list.vue"]
    assert plain >= _JAVASCRIPT_ONLY
    assert not [rule for rule in plain if rule.startswith("@typescript-eslint/")]
    assert _ANY in found["rows.ts"]
    # The import alias is unknown to import-x until the project says more.
    assert {_ANY, "import-x/no-unresolved"} <= found["typed-list.vue"]


def test_typescript_components_get_every_typescript_rule(child: Path) -> None:
    """The project names the converted ones; the others keep the JavaScript rules."""
    (child / "eslint.config.js").write_text(_MIXED_CONFIG)
    source = child / "frontend" / "src"
    (source / "plain-list.vue").write_text(_script(_JAVASCRIPT_BODY))
    (source / "typed-old.vue").write_text(_script(_JAVASCRIPT_BODY, ' lang="ts"'))
    (source / "typed-list.vue").write_text(_TYPED)

    found = lint(child)

    assert found["plain-list.vue"] >= _JAVASCRIPT_ONLY
    assert found["typed-old.vue"] >= _READS_JAVASCRIPT
    assert not _JAVASCRIPT_ONLY & found["typed-old.vue"]
    assert found["typed-list.vue"] == {_ANY}


def test_typescript_gets_the_same_rules_in_both_kinds_of_file(child: Path) -> None:
    """A converted component and a .ts file differ only in Vue's own rules."""
    (child / "eslint.config.js").write_text(_MIXED_CONFIG)

    component = severities(child, "frontend/src/typed-list.vue")
    module = severities(child, "frontend/src/rows.ts")

    differing = {
        rule
        for rule in component.keys() | module.keys()
        if component.get(rule, OFF) != module.get(rule, OFF)
    }
    # The last two only carry state for the other rules in a component.
    assert differing == {
        *_SCRIPT_SETUP_RULES,
        "vue/comment-directive",
        "vue/jsx-uses-vars",
    }
