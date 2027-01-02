# devenv News

## v0.17.0

### ✨ Added

- `make update` fails when a package in `patchedDependencies` has moved to a
  version its patch is not for, and says what to do. bun only warns.

## v0.16.2

### 🐛 Fixed

- The API types targets, and `make lint` with them, no longer print the schema
  command's warnings when it succeeds.

## v0.16.1

### 🐛 Fixed

- A TypeScript frontend whose Vite config imports `cfg/browser-floor.js` type
  checks and builds again.

## v0.16.0

### ✨ Added

- The `api_types` feature generates a frontend's API types from the backend's
  OpenAPI schema. Set `schema-command` in `[tool.devenv.api-types]` and run
  `make build-api-types`.

## v0.15.1

### ♻️ Changed

- The shipped ESLint configs and `cfg/browser-floor.js` carry JSDoc types, which
  editors show and check.

## v0.15.0

### ✨ Added

- The `vue` preset lints `.vue` files with `eslint-plugin-vuetify`'s Vuetify 4
  rules, which report components, props, slots and classes that Vuetify removed.
  Look over what `make fix` changes: some fixes alter how a page looks.

### 🐛 Fixed

- The `node_root` feature declares `globals`, which `cfg/eslint.config.base.js`
  imports.

## v0.14.0

### ✨ Added

- The `frontend` feature lints TypeScript with typescript-eslint's recommended
  rules. With `vue` there is nothing to add to `eslint.config.js`; without it,
  spread `frontendConfig` from `cfg/eslint.config.frontend.js` after
  `webConfig`.
- The `vue` preset lints `<script lang="ts">` components as TypeScript, beside
  JavaScript ones. Spread `typescriptComponents()` from
  `cfg/eslint.config.vue.js` once they are all TypeScript, or give it the globs
  of those that are.
- `make lint` runs the `typecheck` script of `frontend/package.json` if it has
  one. `make typecheck-frontend` runs it alone.

## v0.13.1

### ✨ Added

- `bin/pm` finds a django project kept in a subdirectory such as `backend/`,
  when `[tool.uv.build-backend] module-root` names it.

### 🐛 Fixed

- `make version` sets the version in the root `package.json` and in
  `frontend/package.json`, not in the frontend's alone.
- The `vue` preset no longer reports `unicorn/prefer-top-level-await` and
  `unicorn/no-top-level-assignment-in-function` in `.vue` files.

## v0.13.0

### ✨ Added

- The `vue` feature adds `vue`, `vuetify`, `vite`, `@vitejs/plugin-vue` and
  `vite-plugin-vuetify` to `frontend/package.json`, or raises them to devenv's
  versions. A project's own higher versions stay.

## v0.12.0

### ✨ Added

- The `vue` feature lints `.vue` files with the JavaScript and browser rules,
  Vue's recommended rules and scoped CSS rules. Run
  `uv run ../devenv/scripts/add_features.py vue`, then `make update-devenv`, and
  spread `vueConfig` from `cfg/eslint.config.vue.js` after `webConfig` in
  `eslint.config.js`, in place of any Vue setup of your own.
- The `django` feature adds `django-types` to the `lint` dependency group and
  `pytest-django` to the `test` group.

### ♻️ Changed

- The CI workflows run `actions/checkout` v7 and `setup-uv` v10, which no longer
  prunes the uv cache it saves.

## v0.11.0

### 💥 Breaking Changes

> [!WARNING]
>
> - The `frontend` feature runs the scripts in `frontend/package.json` and no
>   longer needs a `frontend/Makefile`. `build` and `test:ci` are required,
>   `clean` and `dev` optional.
> - The root `make fix` and `make lint` cover `frontend/`. Move the lines of
>   `frontend/.prettierignore` to the root's, each with its `frontend/` path,
>   and delete any ESLint config in `frontend/`.
> - `frontend` requires `web`. In a project without it, run
>   `uv run ../devenv/scripts/add_features.py web` before updating.

### ✨ Added

- `make dev-frontend` runs the frontend's dev server.

### ♻️ Changed

- Each project now owns its `.browserslistrc`. The update installs the default
  browser floor where the file is missing and never replaces one that exists.

## v0.10.0

### ✨ Added

- The `docs` feature no longer needs `python`. A project without `python` gets a
  `pyproject.toml` that holds only what `make docs` runs.

### ♻️ Changed

- Turning a feature off also deletes the config files only it merged, such as
  `.readthedocs.yaml`, if the project never changed them.

## v0.9.2

### ♻️ Changed

- Only the `frontend` feature tells the Python tools and the sdist about
  `frontend/`. The update removes those `pyproject.toml` entries from projects
  without it.

## v0.9.1

### 🐛 Fixed

- The update drops the `djlint` that older boilerplate left in the `lint` group
  of projects without `django`.
- The update removes old copies of `bin/prettier-nginx.sh`, `cfg/django.mk` and
  `cfg/frontend.mk` from projects without their feature.

## v0.9.0

### 💥 Breaking Changes

> [!WARNING]
>
> - Browser lint, the browser floor and nginx formatting moved from `node_root`
>   to a new `web` feature. In a project with web code, run
>   `uv run ../devenv/scripts/add_features.py web` before updating, and spread
>   `webConfig` from `cfg/eslint.config.web.js` after the base config. Without
>   `web`, the update removes `.browserslistrc`, `cfg/browser-floor.js` and six
>   node packages.
> - Import `browserFloor` from `cfg/eslint.config.web.js`.
> - `JS_PRESETS` and the base config no longer have the `compat` and
>   `no-unsanitized` rules, the browser's globals or HTML files. Add
>   `WEB_JS_PRESETS` wherever you extend `JS_PRESETS` onto browser code.

### ✨ Added

- The `web` feature, for projects with code that a browser runs.

### 🐛 Fixed

- The update keeps a retired `package.json` package or value that another
  enabled feature still ships.

## v0.8.0

### ✨ Added

- `.browserslistrc` sets one browser floor for every project's web code: iOS and
  Safari 16.6, Chrome 138 and Firefox 140.
- `browserFloor(files)` in the ESLint base config holds a project's browser code
  to the floor, `.vue` files included, and `cfg/browser-floor.js` exports it as
  a Vite build target.

### ♻️ Changed

- The update removes devenv's `browserslist` queries from `package.json`. Remove
  any of your own, since browserslist refuses a project with both.

## v0.7.0

### 💥 Breaking Changes

> [!WARNING]
>
> - `devenv-check.yml` drops its `matrix`, `ci-target`, `container` and `runner`
>   inputs. Set them in `[tool.devenv.ci]` in `pyproject.toml` instead, and drop
>   any `with:` that passed them.

### ✨ Added

- Per-project CI settings live in `[tool.devenv.ci]` in `pyproject.toml`, and
  `make lint` checks them.
- The standard `ci.yml` releases a project's Docker image to ghcr.io before PyPI
  when `[tool.devenv.ci]` has `docker-release = true`, and mirrors final
  releases to Docker Hub when the `DOCKER_PASS` secret is set.

## v0.6.1

### 🐛 Fixed

- The release scripts `bin/release-tag.sh`, `bin/release_info.py` and
  `bin/release_discord.py` ship with the `ci` feature, not `python`. The update
  removes them, and the ruff ignore for `bin/release_info.py`, from projects
  without `ci`.

## v0.6.0

### ✨ Added

- Final releases post their NEWS.md section to Discord, as a card linked to the
  GitHub Release, once the repository has a `DISCORD_RELEASES_WEBHOOK` Actions
  secret. A project that owns its `ci.yml` passes the secret to
  `devenv-release.yml` as `discord-webhook`.

## v0.5.2

### 🐛 Fixed

- `bin/release-tag.sh` passes `make lint` under shfmt's development builds,
  which `mvdan/shfmt:latest` now ships. They indent an array's continuation line
  differently from 3.15.0, so the script no longer wraps one.

## v0.5.1

### 🐛 Fixed

- `make lint` no longer crashes on Markdown files with
  `@stylistic/eslint-plugin` 6.1.0. Its rules now lint only JavaScript and the
  scripts in HTML files.

## v0.5.0

### 💥 Breaking Changes

> [!WARNING]
>
> - `make lint`, and so CI, type checks Python with ty instead of basedpyright.
>   `make typecheck` runs ty too. basedpyright moves to `make pyright`.

## v0.4.6

### 🐛 Fixed

- The python template no longer adds `pytest-asyncio` to the `test` group. No
  project used it, and it printed an unset `asyncio_default_fixture_loop_scope`
  deprecation warning from every pytest-xdist worker. A project that does not
  use it can drop it, and `asyncio_mode` with it, since `--strict-config`
  rejects that key once the plugin is gone.

## v0.4.5

### 🐛 Fixed

- `make lint` and `make fix` skip `tasks/` in every tool. ruff, basedpyright,
  ty, vulture, radon and the shell, Dockerfile and Django template checks now
  leave it alone, as ESLint, Prettier and codespell already did.

## v0.4.4

### ✨ Added

- The README says a `frontend` project's `frontend/` must run ESLint and
  Prettier itself; the root lint and fix skip it.

### 🐛 Fixed

- `make lint` no longer fails on `@stylistic/list-style` errors that `make fix`
  cannot clear.

## v0.4.3

### 💥 Breaking Changes

> [!WARNING]
>
> - `init-project.sh` and `convert-project.sh` set up only `common` and the
>   features listed. List `python`, `node` and `node_root` for a project that
>   needs them.

### 🐛 Fixed

- Projects without `docs` no longer get the `docs` dependency group or install
  Zensical.

## v0.4.2

### 🐛 Fixed

- `make update-devenv` also retires the remark rules a child kept for itself:
  `lint-no-duplicate-headings-in-section` with `lint-no-duplicate-headings` off,
  and its package. `markdown/no-duplicate-headings` does their job. Left behind,
  the `remarkConfig` turned on remark-language-server in editors, whose
  formatting escaped GitHub alerts to `> \[!WARNING]`.

## v0.4.1

### ✨ Added

- Turning a feature off is a `Makefile` edit: `make update-devenv` deletes each
  file the feature ships that is still identical to devenv's copy, such as
  `cfg/node.mk`, `cfg/node_root.mk`, `cfg/eslint.config.base.js` and
  `bin/kill-eslint_d.sh` for `node` and `node_root`, and prints each one. A file
  the project changed stays, and so does one from an older devenv, so update
  once with the feature still on before turning it off.

## v0.4.0

### 💥 Breaking Changes

> [!WARNING]
>
> - `common` no longer runs `bun run fix` and `bun run lint`; `node_root` runs
>   them from its own `fix::` and `lint::`. A project with `common` and a
>   `package.json` but without `node_root` has to run them itself.
> - `node_root` requires `node`.

### ✨ Added

- A project needs bun only when it enables `node`. common's `make fix` and
  `make lint` run without it, and `.prettierignore` comes from `node_root`.
- `init-project.sh --no-defaults common [FEATURE ...]` sets up a project with
  only the features listed, for a shell or Docker project with no Python and no
  node. The starter `Makefile` has every feature include but common's commented
  out, and `add_features.py` uncomments the chosen ones.
- The `.gitignore` lines for Python, node and Docker come from those features,
  so a project without them starts with a short one. A project that has the
  lines keeps them.

## v0.3.5

### ✨ Added

- `scripts/news_normalize.py` wraps `🗑️ Deprecated` items in a `> [!NOTE]` and
  moves items that raise or drop the required Python version to
  `💥 Breaking Changes`.

## v0.3.4

### 🐛 Fixed

- `make update-devenv` stops a running eslint_d, so the next `make fix` and
  `make lint` use the updated ESLint config.

## v0.3.3

### ✨ Added

- devenv's README documents the callout form that survives `make fix`: the
  `> [!NOTE]` line, a bare `>` line, then the text. Without the bare line
  `make fix` joins the text onto the marker, which breaks the callout on GitHub
  and in Zensical.

### 🐛 Fixed

- Markdown lint accepts GitHub callouts (`> [!NOTE]`, `[!TIP]`, `[!IMPORTANT]`,
  `[!WARNING]`, `[!CAUTION]`), so `make fix` and `make lint` pass on them.

## v0.3.2

### ✨ Added

- The docs theme matches zensical.org's: primary `indigo`, accent `orange` and
  the dark `slate` scheme. `make update-devenv` moves a child's `deep purple`
  primary to `indigo` and keeps any other it chose.
- Admonitions (`!!! note`, and `??? note` to collapse) and GitHub-style callouts
  (`> [!NOTE]`, which GitHub renders too) are enabled in `zensical.toml`.
- A scalar in a `.remove.toml` swaps a child's equal value for the template's
  current one in the same update, as one in a `.remove.yaml` does. It used to
  drop the key, and the template's value came back only on the next update.

### 🐛 Fixed

- A dotted key a template adds to a table the child already has, such as
  `pymdownx.details = {}`, stays a dotted line. It was written as a `[header]`
  table, which took the child's own lines after it into that table.

## v0.3.1

### 🐛 Fixed

- update-devenv also reads the enabled features from the Makefile includes, so a
  child whose old `cfg/<feature>.mk` lacks the `DEVENV_<FEATURE>` export is no
  longer skipped. An old `cfg/docs.mk` without it lost its mkdocs files and got
  no `zensical.toml`.
- `site/`, the docs build output, is skipped by codespell and ESLint, so
  `make lint` passes after `make docs`.

## v0.3.0

### ✨ Added

- The docs feature builds with Zensical instead of MkDocs. `zensical.toml`
  replaces `mkdocs.yml`, which update-devenv deletes: move `site_name`,
  `site_description`, `site_author` and `nav` from `git diff mkdocs.yml` into
  `[project]` of the new `zensical.toml`, and add
  `site_url = "https://<slug>.readthedocs.io/"`. API pages: replace mkapi with
  `mkdocstrings-python` in the docs group, then add
  `[project.plugins.mkdocstrings]` and `[project.plugins.api-autonav]` with
  `modules = ["<package>"]`. Read the Docs installs the docs group with uv, so
  `docs/requirements.txt` goes; `docs/style.css` goes too, the theme is
  Zensical's own.

### 🐛 Fixed

- `make docs` builds into `site/`, now ignored. It never worked: mkdocs refused
  `docs/site` inside `docs_dir`.

## v0.2.11

### ✨ Added

- complexipy 8.1, which parses Python 3.15. `make fix` applies its refactors to
  functions over the complexity limit; `make fix-complexity` applies only those.
- `make prune-branches` deletes local branches except `main`, `master`,
  `develop`, `pre-release`, checked-out ones and those in `.keep-branches`.
- With frontend, the root lint leaves `frontend/` to its own lint.
- CI uploads the coverage HTML report.

### 🐛 Fixed

- `__snapshots__` is no longer gitignored, so snapshot baselines can be
  committed.
- `bin/release-tag.sh publish` no longer fails at random deciding whether a
  release is the latest.
- `bin/manage.py` run directly imports the project from its own root, not
  another installed copy.
- `make update-devenv` formats Makefiles with mbake 1.5, as `make fix` does, so
  the two no longer disagree about the final newline.

## v0.2.10

### 🐛 Fixed

- Workflows are linted in the CI image too. Without `.git`, calls into local
  reusable workflows are not checked.

## v0.2.9

### ✨ Added

- CI lints shell scripts, Dockerfiles and workflows: a missing lint tool fails
  instead of being skipped. Add shellcheck, shellharden, shfmt, hadolint,
  dockerfmt and actionlint to your Dockerfile's CI stage (recipe under GitHub
  Actions in devenv's README); native mode installs them with brew.

## v0.2.8

### ✨ Added

- GitHub Actions jobs run on `ubuntu-latest`, and Read the Docs builds on
  `ubuntu-lts-latest`. A `.readthedocs.yaml` still on `ubuntu-24.04` moves to
  it; any other `build.os` is left alone.

## v0.2.7

### 🐛 Fixed

- common no longer needs node_root; fix and lint skip missing `package.json`
  scripts.

## v0.2.6

### 🐛 Fixed

- `[tool.pytest.ini_options]` is deleted from `pyproject.toml`. Move any
  settings of your own from it (see `git diff pyproject.toml`) to
  `[tool.pytest]` as native TOML values.

## v0.2.5

### 🐛 Fixed

- ESLint ignores build output, caches and venvs in subdirectories too, such as
  `frontend/dist/`.

## v0.2.4

### ✨ Added

- New projects start on Python 3.15.
- devenv's own scripts run on Python 3.15, which uv installs, and read TOML 1.1
  pyproject files.
- ruff 0.17 is the lint floor.

## v0.2.3

### 🐛 Fixed

- `bin/collectstatic.sh` asks django whether there is anything to collect and
  skips, saying why, when `django.contrib.staticfiles` is not installed,
  `STATIC_ROOT` is unset or no finder has files. It used to fail `make build`
  with "Unknown command" in a project with no static files.
- The python pyproject template no longer ships one project's sdist globs
  (`img/**`, `mock_comics/**`, `.picopt_treestamps.yaml`, `.env.platforms`). The
  docs and frontend features now add their own (`docs/**`, `mkdocs.yml`,
  `.readthedocs.yaml`; `frontend/**`). `package-lock.json` is retired from
  `source-include` and the codespell skip list.
- `.claude` is retired from the ignore files. Only `.claude/settings.local.json`
  and `.claude/worktrees/` are ignored now, so a project's `.claude/rules/`,
  `settings.json`, commands and agents can be committed, which is what Claude
  Code expects.

## v0.2.2

### 🐛 Fixed

- django no longer needs frontend. collectstatic still builds the frontend first
  when the frontend feature or the project defines `build-frontend`.

## v0.2.1

### 🐛 Fixed

- common no longer needs python, and runs the latest mbake.

## v0.2.0

### 💥 Breaking Changes

> [!WARNING]
>
> - Features declare what they need and update-devenv refuses an incomplete set:
>   django needs frontend and python; gha_std needs ci; ci and docs need python;
>   common needs python and node_root.
> - `scripts/add_makefiles.py` is now `scripts/add_features.py`.
> - `make fix-sh` and `make lint-sh` run `bin/sh-tools.sh`; `fix-sh.sh`,
>   `lint-sh.sh`, `lint-darwin.sh` and `type-python.sh` are retired.
> - django's `prod-server` target moved to codex, the one project it ran.
> - Value retirement files are `<template>.remove<ext>` siblings.

### ✨ Added

- update-devenv stamps `.devenv-version`, prints devenv news since the last
  update, and no longer deletes a file retired before that.
- Merges keep the project's comments, order, formatting and YAML tags, and add
  new template list items to existing projects.
- A missing lint tool prints `skipped: <tool> not installed` instead of passing
  silently, and shell, docker and complexity checks run off macOS.
- `UPDATE_DEVENV_FLAGS=--no-update-deps` skips `bun update`.
- django ships `bin/collectstatic.sh` and declares djlint.
- Third-party GitHub Actions are pinned by SHA and every job has a timeout.

### 🐛 Fixed

- init and convert keep existing files and include every feature asked for.
- A second update changes nothing.
- pyproject descriptions with commas, pytest `addopts` order, author tables and
  project-only package.json script steps survive merges.
- The lint holes: every Dockerfile, shell script and django template is checked,
  outside `node_modules` too.
- `bin/` scripts run on macOS's stock bash 3.2, and release tagging on its
  python 3.9.
- `make help` no longer runs targets together, and stays quiet without a
  terminal.
- Ignore files sort the same on every machine.
- The develop CI gate no longer runs for branches like `vulture-fix`, and a main
  CI run is never cancelled between the PyPI upload and the tag.
