// Types for the ESLint plugins that ship none, as far as the configs in copy/
// use them. devenv's own type check reads this file; no project receives it.

declare module "eslint-plugin-no-unsanitized" {
  import type { Config } from "eslint/config";

  const plugin: { configs: { recommended: Config } };
  export default plugin;
}

declare module "eslint-plugin-no-use-extend-native" {
  import type { Config } from "eslint/config";

  const plugin: { configs: { recommended: Config } };
  export default plugin;
}

declare module "eslint-plugin-promise" {
  import type { Config } from "eslint/config";

  const plugin: { configs: { "flat/recommended": Config } };
  export default plugin;
}
