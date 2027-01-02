# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with
code in this repository.

## What This Repo Is

A **boilerplate parent configuration system** that houses generic configs and
scripts for managing development environments. It sits as a sibling directory
(`../devenv`) to child projects that reference it. It non-destructively merges
parent configs into child projects via feature-flag-driven scripts, and can be
re-run at any time (`make update-devenv`). README.md documents it for users.

This repo dogfoods its own configuration system: its root Makefile enables the
`common`, `python`, `node`, `node_root` and `web` features with `DEVENV_SRC` set
to itself.

## Edit Sources, Not Outputs

This repo dogfoods itself, so most root-level files are **generated outputs**,
not sources. Editing them directly is almost always wrong — your changes will be
clobbered the next time `make update-devenv` runs, and CI fails when the root
drifts from its sources.

**Never edit directly** (downstream — regenerated from sources):

- `./bin/` — sourced from `copy/*/bin/`
- `./cfg/` — sourced from `copy/*/cfg/`, except `cfg/devenv.mk`

**Rarely edit directly** (downstream — merged from sources):

- `./pyproject.toml` — merged from `merge/*/pyproject-template.toml`
- `./package.json` — merged from `merge/*/package.json`
- The root dotfiles (`.gitignore`, `.prettierignore`, ...) — merged from
  `merge/*/`

Values only this repo needs (its own dependency groups, `extraPaths`) are fine
to add to the root `pyproject.toml`; the merge keeps them.

**Hand-maintained** at the root: `Makefile`, `cfg/devenv.mk`,
`eslint.config.js`, `tsconfig.json`, `types/`, `NEWS.md` and
`.github/workflows/ci.yml`.

**Edit these instead** (the actual sources):

- `copy/` — files copied wholesale into child projects (and into this repo's own
  root, since it dogfoods)
- `merge/` — config templates merged into child projects
- `init/` — one-time starter files for new projects
- `scripts/` — the merge/copy machinery itself

When in doubt, find the file under `copy/`, `merge/`, or `init/` first. If a
root-level file has a counterpart in one of those directories, the root file is
the output.

## Common Commands

```bash
make install            # uv sync all groups, bun install
make fix                # mbake, eslint/prettier, sort ignore files, shell fixes, ruff
make lint               # the same checks without fixing, plus ty, vulture,
                        # complexity and codespell
make pyright            # basedpyright, a second opinion that lint does not run
make test               # pytest; T=tests/test_foo.py for one file
uv run pytest -q tests/test_pipeline.py   # without coverage noise
make update-devenv UPDATE_DEVENV_FLAGS=--no-update-deps   # dogfood the root
```

Run `make fix lint test` before committing. After editing `copy/` or `merge/`,
run the dogfood update and commit the root outputs it changes.

## Architecture

### Feature-Flag System

Child project Makefiles include `cfg/<feature>.mk`, which sets and exports
`DEVENV_<FEATURE>`. Update also counts each uncommented include itself, so a
`.mk` too old to export its flag is not skipped. `scripts/_devenv_common.py`
`FEATURES` is the one registry: each feature's requirements, whether new
projects get it, and the canonical include order. Update and `add_features.py`
refuse an unknown feature or an unmet requirement.

| Feature     | Config             | Purpose                                                                                                  | Requires             |
| ----------- | ------------------ | -------------------------------------------------------------------------------------------------------- | -------------------- |
| `common`    | `cfg/common.mk`    | lint/fix/clean/update-devenv targets, help; Makefile and shell lint                                      |                      |
| `python`    | `cfg/python.mk`    | Python install/lint/test/build/publish targets                                                           |                      |
| `node`      | `cfg/node.mk`      | Node install/update targets                                                                              |                      |
| `node_root` | `cfg/node_root.mk` | Root-level Node package.json, eslint and prettier lint/fix                                               | `node`               |
| `web`       | `cfg/web.mk`       | Browser lint for JS and HTML, the browser floor, nginx formatting                                        | `node_root`          |
| `docs`      | `cfg/docs.mk`      | Zensical build/serve targets                                                                             |                      |
| `frontend`  | `cfg/frontend.mk`  | Runs the scripts of `frontend/package.json`: build, test, typecheck, clean, dev; ESLint for TypeScript   | `web`                |
| `vue`       | `cfg/vue.mk`       | ESLint for Vue single-file components; the core Vue packages in `frontend/`                              | `frontend`           |
| `api_types` | `cfg/api_types.mk` | The frontend's API types from the backend's OpenAPI schema, `[tool.devenv.api-types]`                    | `frontend`, `python` |
| `django`    | `cfg/django.mk`    | djlint, collectstatic before the build                                                                   | `python`             |
| `docker`    | `cfg/docker.mk`    | Dockerfile lint/fix                                                                                      |                      |
| `ci`        | `cfg/ci.mk`        | Reusable GitHub Actions workflows (check, Docker, release), actions, release scripts, `[tool.devenv.ci]` | `python`             |
| `gha_std`   | `cfg/gha_std.mk`   | The one standard `ci.yml` composing them, which every `ci` project runs                                  | `ci`                 |

A child's `cfg/<project>.mk` that devenv does not ship (codex's `cfg/codex.mk`)
is project-owned; put project-specific targets there, never in a feature `.mk`.

With `frontend`, `frontend/` is a node project without a Makefile.
`cfg/frontend.mk` runs its `package.json` scripts with `bun run --cwd frontend`:
`build` and `test:ci` are required, `clean`, `typecheck` and `dev` optional.
`typecheck-frontend` is hooked into `lint::`. The root lint and fix cover
`frontend/` with the root's ESLint config and packages; `lint-frontend` and
`fix-frontend` are the same run on `frontend/` alone and are not hooked into
`lint::` and `fix::`. `merge/frontend/package.remove.json` takes the
`--ignore-pattern frontend/` of 0.10.0 and older out of the root scripts.
`merge/frontend/pyproject-template.toml` excludes `frontend/` from the root's
Python tools and ships it in the sdist; the python template has no `frontend`
entry.

`docs` works with or without `python`. With it, python's merge reads
`merge/docs/pyproject-template.toml`; without it, docs merges
`merge/docs/pyproject-docs.toml`, which holds only the `docs` dependency group,
through a `ConfigMerge` marked `unless="python"`. Both hold the Zensical spec,
and a test requires them to match.

A project's `.browserslistrc` is the one place its browser floor is declared.
The project owns it: `copy/web/.browserslistrc` is the default, and
`PROJECT_OWNED` in `copy_files.py` keeps updates from replacing it.
`cfg/browser-floor.js` reads it, for `browserFloor(files)` in
`cfg/eslint.config.web.js` and for a Vite `build.target`; it imports only
`node:` built-ins, since a Vite config in `frontend/` loads it. `FLOOR_APIS` in
the web config pairs each API newer than some supported browser with the `es-x`
rules that forbid it and the `unicorn` and `regexp` rules whose fixes introduce
it, and MDN's data decides which side is on. Projects opt in by calling
`browserFloor()`.

`cfg/eslint.config.frontend.js` lints `.ts` files: `TS_PRESETS` is
typescript-eslint's `recommended`, which needs no type information, and the
`import-x` rules that `tsc` replaces, turned off. `merge/frontend/package.json`
ships `typescript-eslint` alone. Its peer range is what keeps the root's
TypeScript below 6.1 while `frontend/` runs 7, so never ship a `typescript`
dependency or override: in a bun workspace a root override reaches `frontend/`.

`VUE_PRESETS` in `cfg/eslint.config.vue.js` holds only the two Vue plugins,
`eslint-plugin-vuetify` and the rules that clash with Vue code, turned off. They
go after `TS_PRESETS`, whose parser would otherwise win on `.vue` files.
`vueConfig` includes `frontendConfig` and hands a component's script to a parser
by its `lang`. Rules go by file name, so a JavaScript component and a TypeScript
one get the same: `TS_SYNTAX_ONLY`, the recommended rules that report nothing in
JavaScript. The rest, listed in `READS_JAVASCRIPT`, come with
`typescriptComponents(files)`. When a typescript-eslint bump adds a rule to
`recommended` that also reports JavaScript, add it there. `vueConfig` extends
`JS_PRESETS`, `WEB_JS_PRESETS` and `VUE_PRESETS` onto `.vue` files and applies
those rule-offs to `frontend/**`. `merge/vue/package.json` puts the plugins in
the root `package.json`, and `merge/vue/frontend/package.json` puts the packages
every Vue frontend shares in `frontend/package.json`, through a `ConfigMerge` of
its own. devenv has no `frontend/` and cannot enable `frontend` or `vue`, so it
holds the same packages as its own devDependencies for
`tests/test_eslint_frontend.py` and `tests/test_eslint_vue.py`.

`api_types` runs `typed-openapi` through `bin/build-api-types.py`. The output
path, `frontend/src/api-schema.ts`, is fixed, so that devenv can keep other
tools off it: `merge/api_types/` has the Prettier and codespell lines, and
`frontendConfig` has the ESLint ignore, because an `eslint-disable` comment in
the file is itself reported. `cfg/api_types.mk` makes `lint-api-types` a
prerequisite of three targets in `frontend.mk`. `test-frontend` is a
double-colon target, so `api_types` comes before `frontend` in `FEATURES`, or
the tests would run first. devenv holds `typed-openapi` as its own devDependency
for `tests/test_build_api_types.py`.

Browser-only lint is split from `node_root` by plugin, not by rule: a plugin
that only browser or web-server code needs goes in `web`, and one with some DOM
rules stays in `node_root`, where they are inert. devenv has no browser code: it
enables `web` so that its root and `node_modules` hold what the tests need, and
its `eslint.config.js` uses the base config alone.

The `.js` files stay JavaScript: projects import them by name, and most have no
TypeScript. Each has JSDoc types, and `make typecheck-js`, part of devenv's own
`make lint`, checks them in strict mode with TypeScript 7, which is what a
frontend compiles with. It is installed as `typescript-7`; `typescript` stays at
6 because ESLint's plugins load its JavaScript API, which 7 lacks, and ESLint
crashes without it. The ESLint configs start with `// @ts-check` for editors.
`browser-floor.js` must not: a frontend's own tsc reads it through its Vite
config, with `allowJs` and sometimes without the root's `node_modules`, and
would report what it cannot resolve. `rootDirs` in `tsconfig.json` makes tsc
read every `copy/<feature>` and `init/node_root` as the root of one project, so
that `./eslint.config.base.js` resolves from another feature's `cfg/`: add a new
feature with `.js` files there. `types/` declares the plugins that ship no
types. `tsconfig.json`, `types/`, `typescript`, `typescript-7` and `@types/node`
are devenv's alone; never put them in `copy/` or `merge/`. Give a value a type
with a comment or a cast, never by changing what runs.

### Key Directories

- `copy/<feature>/` — files copied to child projects on every update: `bin/`
  scripts and `cfg/*.mk`; `copy/ci` and `copy/gha_std` also ship `.github/`
- `merge/<feature>/` — config templates merged into child projects
- `init/<feature>/` — starter files copied once and never over an existing file;
  `X.init.js` installs as `X.js`
- `scripts/` — update, init and merge scripts
- `bin/`, `cfg/` — this repo's own copies (outputs)

### Scripts

Each entry point carries PEP 723 inline metadata with
`requires-python = ">=3.15"`, so `uv run scripts/<name>.py` runs it in its own
environment. The scripts lean on 3.15: text I/O has no `encoding=` argument
(UTF-8 mode is the default), annotations need no `__future__` import, copies go
through `Path.copy(..., preserve_metadata=True)` and anchored matches use
`re.prefixmatch`. Third-party and annotation-only imports in `scripts/` and
`tests/` are PEP 810 `lazy` imports, not `TYPE_CHECKING` blocks, so a run loads
only the libraries its mergers need; ruff's `require-lazy` (TID254) holds mbake,
packaging, ruamel, semver and tomlkit to it, and module-level code must not
touch a lazy name. `copy/*/bin/*.py` run in children on 3.11 and keep
`TYPE_CHECKING`. PEP 798 unpacking and `frozendict` pass ty and ruff but fail
`make pyright`; `tasks/python315.md` tracks them.
`tests/test_script_metadata.py` requires every third-party import (including
through sibling modules) to be declared.

- `update_devenv.py` — `make update-devenv`: deletes retired files, merges
  dotfiles, copies feature files, deletes the files of features the project does
  not enable that still hold devenv's bytes (`delete_disabled_files` in
  `copy_files.py`, `delete_disabled_configs` for the merged ones), stops a
  running eslint_d with the `bin/kill-eslint_d.sh` it just copied, runs the
  three config mergers in process through their CLI `main(argv)`, runs
  `bun install` at the root and beside any other merged `package.json`, formats
  the merged files, writes `.devenv-version` and prints NEWS since the previous
  stamp
- `add_features.py` — copies feature files and adds the Makefile includes;
  `--init` and `--convert` also install `init/` starters
- `init-project.sh`, `convert-project.sh` — thin wrappers around
  `add_features.py` and a first `make update-devenv`
- `merge_dotfiles.py` — merges ignore files and rc files based on active
  `DEVENV_*` flags
- `merge_package_json.py` — deep-merges `package.json` with semver resolution
- `merge_toml.py` — merges `pyproject.toml` and `zensical.toml` into the
  project's own document
- `merge_yaml.py` — round-trip (ruamel.yaml) merge of `.readthedocs.yaml` and
  `compose.yaml`
- `copy_files.py` — the copy step; `_makefiles.py` — include editing and mbake
- `update_children.py` — runs `make update-devenv` (then `update` and `fix` with
  `-u` and `-f`) in each sibling of devenv's main checkout whose Makefile
  includes `cfg/common.mk`, with `DEVENV_SRC` set to the checkout it runs from;
  a git-ignored `.update-children` in the main checkout limits it to the names
  it lists; it skips projects with uncommitted changes unless `--dirty`, and
  drops `VIRTUAL_ENV` and `DEVENV_<FEATURE>` from their environment
- `fix-dir.sh` — fixes or lints (`--lint`) a directory that is not a devenv
  project, such as `~/bin`: runs `copy/common/bin/sh-tools.sh` there, then ruff
  from devenv's `lint` group, which reads the directory's own ruff config;
  copies nothing in

In every merger the project's file is passed last and its values win.

### Retirement

Merges only add, so retiring something devenv used to ship needs an entry.
`update-devenv` then removes it from each child repo. A feature the child turns
off needs none: its unchanged `copy/` files and merged files go on their own.

- `remove_files.txt` — files to delete
- `remove_node_packages.txt` — node packages to drop from every dependency
  section of `package.json`
- `remove_dotfile_lines.txt` — lines to drop from every merged dotfile
- `merge/<feature>/<stem>.remove<ext>` — values to drop from what
  `merge/<feature>/<stem><ext>` merges, same format, same key path, such as
  `merge/python/pyproject-template.remove.toml` (`tool.codespell.skip`) and
  `merge/node_root/package.remove.json` (`browserslist`). An emptied table or
  object is removed. An empty TOML table drops the whole table at its key path
  (`tool.pytest.ini_options`). A TOML or YAML scalar swaps the child's equal
  value for the template's (`build.os` in `.readthedocs.yaml`,
  `project.theme.palette.primary` in `zensical.toml`), or drops it where the
  template has none (`mkdocs.configuration`, `tool.codespell.check-hidden`). An
  object under a `package.json` script swaps each command it names for its value
  in place, keeping only the first copy of the new command
  (`merge/frontend/package.remove.json`). A retired TOML array item that an
  enabled feature's template still ships stays, so python's remove file can
  retire what moved to another feature: `zensical~=0.1` leaves the docs group of
  projects without `docs`. The same goes for a `package.json` array item and for
  a package in `remove_node_packages.txt`: the nginx plugin leaves only the
  projects without `web`. These files are not stamped: they apply on every
  update.

The three `.txt` lists skip blank and `#` lines, and `# since X.Y.Z` marks the
entries below it. A child stamped with that version or later skips them. When
adding an entry, bump `project.version` in `pyproject.toml`, add a `NEWS.md`
section and file the entry under `# since <new version>`.

An ignore-file merge also drops each pattern that another pattern in the same
file covers, read in that file's syntax: `dist/` beside `dist` in a
`.gitignore`, `node_modules` beside `**/node_modules` in a `.dockerignore`.
Broadening a dotfile pattern therefore needs no retirement entry. A file with a
`!` line is left whole.

### Makefile Conventions

- Uses double-colon (`::`) rules to allow multiple definitions of the same
  target; recipes run in include order
- `OVERRIDE_BUILD` / `OVERRIDE_PUBLISH` (any non-empty value) are read when
  `python.mk` is parsed, so they must be set above the includes
- mbake ends every `.mk` with a newline; `help.mk` reads them with `awk 1`,
  which also copes with a file that lacks one
- `mbake validate` runs each `.mk` with `make -n`, so a file whose first target
  would recurse or need files has a dummy `all:: ;` first
- Convert keeps the old Makefile and eslint.config.js as `Makefile.orig.mk` and
  `eslint.config.orig.js`

### Tests

- `tests/test_pipeline.py` runs the whole update twice on scratch children for
  several feature sets with bun, bunx, git and pkill stubbed; the second run
  must change nothing
- Shell script tests run under both the bash on PATH and `/bin/bash` 3.2
  (`tests/conftest.py`); every `copy/*/bin` script must work on bash 3.2
- `tests/test_browser_floor.py` lints through `browserFloor()` in a scratch
  project. When a unicorn or MDN data bump fails it, fix the row in `FLOOR_APIS`
- `tests/test_eslint_stylistic.py` pins the `@stylistic/*` rules the shipped
  base config leaves on. When a `@stylistic/eslint-plugin` bump fails it, turn
  the new rule off in `devenv/prettier-owns-stylistic` if it fights Prettier, or
  add it to `_KEPT`
