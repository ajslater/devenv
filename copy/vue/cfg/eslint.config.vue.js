import eslintPluginVue from "eslint-plugin-vue";
import eslintPluginVueScopedCSS from "eslint-plugin-vue-scoped-css";
import { defineConfig } from "eslint/config";

import {
  CONFIGS,
  FLAT_RECOMMENDED,
  JS_PRESETS,
  PRETTIER_LAST,
} from "./eslint.config.base.js";
import { WEB_JS_PRESETS } from "./eslint.config.web.js";

export const VUE_FILES = ["**/*.vue"];

// Preset rules that clash with how Vue code is written, whatever the project.
// Choices a project makes, such as file name case or `unicorn/no-null`, belong
// in its own eslint.config.js.
const VUE_IDIOMS = {
  name: "devenv/vue-idioms",
  rules: {
    // Alphabetizing keys scrambles component options, Pinia option stores
    // (state, getters, actions) and route tables.
    "perfectionist/sort-objects": "off",
    // Its fix renames `props`, Vue's own word, to `properties`.
    "unicorn/name-replacements": "off",
    // The Options API, mixins and Pinia option stores use `this`.
    "unicorn/no-this-outside-of-class": "off",
  },
};

// Presets for single-file components, for `extends`: the ones a browser's .js
// files get, then Vue's. A project that adds typescript-eslint extends its own
// .ts and .vue block with these, which is why the idioms are among them.
export const VUE_PRESETS = Object.freeze([
  ...JS_PRESETS,
  ...WEB_JS_PRESETS,
  eslintPluginVue.configs[FLAT_RECOMMENDED],
  eslintPluginVueScopedCSS.configs.all,
  VUE_IDIOMS,
]);

// Spread it after baseConfig and webConfig.
const vueConfig = defineConfig([
  {
    ...CONFIGS.js,
    extends: VUE_PRESETS,
    files: VUE_FILES,
    name: "devenv/vue",
  },
  {
    ...VUE_IDIOMS,
    // The stores, routes and mixins beside the components. A pattern ending in
    // `/**` applies to the files other configs lint and adds none: `*.ts` here
    // would have a project without a TypeScript parser lint its .ts files.
    files: ["frontend/**"],
  },
  ...PRETTIER_LAST,
]);

export default vueConfig;
