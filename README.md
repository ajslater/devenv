# AJ's Development Environment

This repo houses generic boilerplate parent configurations and scripts for
managing my development environment. The scripts non-destructively merge these
parent configurations with child projects that use it, and can be re-run at any
time.

This replaces my old boilerplate repo.

## Setup

This repo is intended to sit as a sibling directory to projects that reference
it. The scripts could be expanded to find the files online but that doesn't
currently seem necessary.

The scripts need [uv](https://docs.astral.sh/uv/) and, for the node features,
[bun](https://bun.sh). Each devenv script declares its own Python dependencies
inline (PEP 723) and needs Python 3.15, so `uv run` gives it its own
environment, installing that Python if need be, and nothing has to be installed
into the project first.

### Initializing a new project

```sh
mkdir new_project
cd new_project
../devenv/scripts/init-project.sh [FEATURE ...]
```

This creates a git repo if there is none, installs starter files from `init/`,
copies the feature files, makes the `Makefile` include each feature, and runs a
first `make update-devenv`. It gets `common`, the one default feature, plus the
features listed, and a feature's requirements must be listed with it (`ci` needs
`python`):

```sh
../devenv/scripts/init-project.sh python node node_root
```

sets up a Python project with root-level Node linting. Add `web` if it has code
that a browser runs. With no features listed it sets up a shell project with no
Python and no node toolchain. With `--no-defaults` it gets only the features
listed, which must include `common`.

### Converting a project that used my old boilerplate scripts

```sh
cd old_project
../devenv/scripts/convert-project.sh [FEATURE ...]
```

Like `init-project.sh`, but first keeps the old `Makefile` and
`eslint.config.js` as `Makefile.orig.mk` and `eslint.config.orig.js`. Copy
project-specific sections from them into the new files. Running it again keeps
the first `*.orig.*` files.

Neither script replaces a file the project already has.

### Adding features

```sh
uv run ../devenv/scripts/add_features.py docker docs
make update-devenv
```

This copies the features' files and adds `include cfg/<feature>.mk` lines to the
`Makefile` in the right order, uncommenting them where they exist. Run it with
`-h` for the features.

## Features

Each feature is a `DEVENV_<FEATURE>` flag, set by including `cfg/<feature>.mk`
in the project `Makefile`. A feature that needs another refuses to run without
it: `add_features.py` and `update-devenv` stop with a one-line message.

| Feature     | Adds                                                                                          | Requires             |
| ----------- | --------------------------------------------------------------------------------------------- | -------------------- |
| `common`    | lint, fix, clean, `update-devenv`, help, ignore files, Makefile and shell script lint and fix |                      |
| `python`    | uv install, lint, typecheck, test, build and publish                                          |                      |
| `node`      | bun install and update, eslint_d                                                              |                      |
| `node_root` | eslint and prettier over JS, JSON, Markdown, TOML and YAML; `package.json`                    | `node`               |
| `web`       | browser lint for JS and HTML, `.browserslistrc`, nginx formatting                             | `node_root`          |
| `docs`      | Zensical build and serve                                                                      |                      |
| `frontend`  | install, update, test, build and dev server for `frontend/`; ESLint for TypeScript            | `web`                |
| `vue`       | ESLint for Vue single-file components; the core Vue packages in `frontend/`                   | `frontend`           |
| `api_types` | TypeScript types in `frontend/` for the backend's API, from its OpenAPI schema                | `frontend`, `python` |
| `django`    | djlint, `bin/pm`, collectstatic before the python build                                       | `python`             |
| `docker`    | hadolint and dockerfmt over every Dockerfile                                                  |                      |
| `ci`        | the GitHub Actions building blocks and release scripts below                                  | `python`             |
| `gha_std`   | the standard `ci.yml` that uses them                                                          | `ci`                 |

The order of the includes matters, and `add_features.py` keeps it: `OVERRIDE_*`
is read when `python.mk` is parsed, and `::` recipes run in include order, so
django's collectstatic runs before the python build, and `api_types` brings the
types up to date before the frontend's tests. collectstatic first runs
`build-frontend`, which does nothing unless the frontend feature or the
project's own `cfg/<project>.mk` defines it.

With `django`, `bin/pm` runs Django's management commands through
`bin/manage.py`. That looks for the one package with a settings module in the
project root, or in `[tool.uv.build-backend] module-root` when the project keeps
its packages in a subdirectory such as `backend/`. Set
`[tool.devenv] django-settings-module` when there is more than one.

With `frontend`, `frontend/` is a node project with its own `package.json` and
lockfile, and needs no Makefile. The root targets run its scripts:

| Target                    | Script in `frontend/package.json` |          |
| ------------------------- | --------------------------------- | -------- |
| `make build-frontend`     | `build`                           | required |
| `make test-frontend`      | `test:ci`                         | required |
| `make typecheck-frontend` | `typecheck`                       | optional |
| `make clean-frontend`     | `clean`                           | optional |
| `make dev-frontend`       | `dev`                             | optional |

`make build`, `test`, `clean`, `install` and `update` include the frontend, and
`make lint` runs its type check. A frontend with TypeScript adds a `typecheck`
script such as `tsc --noEmit`, and needs its packages installed to lint. The
root `make lint` and `make fix` cover `frontend/` with the root's
`eslint.config.js`, `.prettierignore` and packages, so `frontend/` must not have
an ESLint config of its own: ESLint would use it instead of the root's.
`make lint-frontend` and `make fix-frontend` run ESLint and Prettier on
`frontend/` alone. The feature's `pyproject.toml` template keeps the root's
Python tools out of `frontend/`, and puts it in the sdist without its
`node_modules`. `make version V=1.2.3` sets the version in the root
`package.json` and in the frontend's.

## Use

Everything is done via the makefile.

```sh
make
```

for help.

### Updating the development environment

```sh
make update-devenv
```

This deletes retired files, merges the dotfiles and config files, copies the
feature files, formats what it merged and stamps the project with devenv's
version in `.devenv-version`. Commit that file. On the next update devenv prints
its news since that version. With the `node` feature it stops any running
eslint_d, which would go on linting with the ESLint config it loaded before.

To turn a feature off, remove its include from the `Makefile` and update: devenv
deletes each file that feature ships if it is still identical to devenv's copy,
and keeps any the project changed. A merged file that no other enabled feature
merges, such as `.readthedocs.yaml`, goes by the same rule.

It also runs `bun update`, which bumps every node dependency. To keep versions
as they are:

```sh
make update-devenv UPDATE_DEVENV_FLAGS=--no-update-deps
```

Merging only adds:

- **Values the project has win.** Template keys it lacks are added. In
  `pyproject.toml` and the YAML files the project's comments, key order, tags,
  anchors and formatting stay too.
- **Arrays and lists** in `pyproject.toml` and the YAML files keep the project's
  order and gain the template's missing items. In `package.json` they are
  sorted, de-duplicated unions, except prettier's `overrides`, which apply in
  order: the template's come first. In `pyproject.toml`, only
  `tool.codespell.skip`, `tool.codespell.ignore-words-list`,
  `tool.codespell.builtin` and `tool.radon.exclude` are comma lists; every other
  string is a plain value.
- **package.json scripts** keep the project's `&&` steps and gain the template's
  missing ones. A command the template changes reaches projects only if the old
  one is retired (below).
- **Dependency specs** keep the higher floor. A bare `>=` beats a bounded range,
  and a protocol spec such as `workspace:` or `catalog:` is kept as written.
  `merge_package_json.py --help` has the details.
- **Ignore files** are sorted bytewise (`LC_ALL=C`) with negations last, and a
  pattern that another one already covers is dropped.

### Patched node packages

`make update` runs `bun update` in the root and in `frontend/`, and then checks
each `patchedDependencies` entry of that folder's `package.json`. bun leaves a
patch out, with only a warning, once `package.json` asks for a newer version of
the package than the patch is for. The check makes that an error, which stops
`make update` there, and its message says how to carry the patch over.

### Updating every project

From devenv, this runs `make update-devenv` in every project beside it, each
sibling directory whose `Makefile` includes `cfg/common.mk`:

```sh
uv run scripts/update_children.py
```

`--update` and `--fix` follow it with `make update` and `make fix` where the
project has those targets. Name projects to update only those; `--dry-run` lists
what would run. A project with uncommitted changes is skipped unless you pass
`--dirty`, and a failure stops only that project. The summary at the end gives
each project's branch and how many files it left uncommitted. Run from a
worktree, it updates the same projects, the ones beside the main checkout, from
the worktree.

To limit it to a set of projects, name them one per line in `.update-children`
in devenv's main checkout. git ignores that file. Blank lines and `#` comments
are skipped:

```text
# The projects update_children.py updates
codex
comicbox
picopt
```

The script then looks at no other directory, and it reports a listed name that
is not a devenv project. Projects named on the command line must be on the list.

### Web code

`web` is for projects with code that a browser runs. The base config lints
JavaScript as Node code; `webConfig`, from `cfg/eslint.config.web.js`, adds the
browser's globals, `eslint-plugin-compat`, `eslint-plugin-no-unsanitized` and
the scripts in HTML files. Spread it after the base config in
`eslint.config.js`:

```js
import baseConfig from "./cfg/eslint.config.base.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";

export default [
    ...baseConfig,
    ...webConfig,
    ...browserFloor(["src/**/*.{js,vue}"]),
];
```

A project that extends `JS_PRESETS` onto files of another kind adds
`WEB_JS_PRESETS` beside it. For TypeScript and Vue the next two features do.

`web` also formats `nginx/http.d/` configs, with `prettier-plugin-nginx` and
`bin/prettier-nginx.sh`.

### TypeScript

`frontend` lints TypeScript. Spread `frontendConfig`, from
`cfg/eslint.config.frontend.js`, after `webConfig` and before `browserFloor()`.
A project with the `vue` feature skips this: `vueConfig` includes it.

```js
import baseConfig from "./cfg/eslint.config.base.js";
import frontendConfig from "./cfg/eslint.config.frontend.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";

export default [
    ...baseConfig,
    ...webConfig,
    ...frontendConfig,
    ...browserFloor(["frontend/src/**/*.{js,ts}"]),
];
```

`.ts` files get the presets a browser's `.js` files get and typescript-eslint's
`recommended`. The rules that `tsc` makes redundant are off: `no-undef`, others
of ESLint's own, and the `import-x` rules that resolve imports. `.js` files are
linted as before, so a frontend can move to TypeScript one file at a time.
Comments are allowed in `tsconfig*.json`.

Rules that need type information are left out. They build a TypeScript program,
which eslint_d would hold in its daemon, and with TypeScript 7.1 they report the
wrong positions in `.vue` files
([typescript-eslint#13375](https://github.com/typescript-eslint/typescript-eslint/issues/13375)).

The update adds `typescript-eslint` to the root `package.json`, and bun installs
a TypeScript it accepts beside it, today 6.0. That one is for ESLint only.
`frontend/package.json` declares the TypeScript that `tsc` runs, which may be
newer. Put neither a `typescript` dependency nor an `overrides` entry for it in
the root `package.json`.

### Vue

`vue` is for a Vue frontend in `frontend/`. Spread `vueConfig` after `webConfig`
and before `browserFloor()`:

```js
import baseConfig from "./cfg/eslint.config.base.js";
import vueConfig from "./cfg/eslint.config.vue.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";

export default [
    ...baseConfig,
    ...webConfig,
    ...vueConfig,
    ...browserFloor(["frontend/src/**/*.{js,ts,vue}"]),
];
```

It lints `.vue` files with the presets a browser's `.js` files get,
`eslint-plugin-vue`'s recommended rules, every `eslint-plugin-vue-scoped-css`
rule and `eslint-plugin-vuetify`'s Vuetify 4 rules, without
`vuetify/no-deprecated-colors`, which reports any class named like a color, such
as `error`. In all of `frontend/` it turns off three preset rules that clash
with Vue code: `perfectionist/sort-objects`, `unicorn/name-replacements` and
`unicorn/no-this-outside-of-class`. In `.vue` files it also turns off
`unicorn/no-top-level-assignment-in-function` and
`unicorn/prefer-top-level-await`, which read `<script setup>` as the top of a
module. `.ts` files in `frontend/` get Vue's rules too.

Read what `make fix` changes for the Vuetify rules before committing it: these
fixes change what a page shows.

Vuetify 4 dropped classes and props that Vuetify 3 had, and a project that is
already on Vuetify 4 may still carry some. Vuetify ignores them without an
error, so that text has had no size of its own since the move, and those props
no effect. The fix writes the Vuetify 4 name in, and the effect comes back:

- A typography class gets its new name: `text-h4` becomes `text-headline-large`,
  `text-body-2` becomes `text-body-medium`, `text-caption` becomes
  `text-body-small`. The text takes that class's size, weight and spacing again.
- A dead prop becomes a live one: `top` on a menu becomes `location="top"`,
  `multi-line` on a snackbar becomes a `min-height`, `filled` on a text field
  becomes `variant="filled"`.

For each one, either keep the fix, which restores what the template was written
to do, or delete the dead class or prop, which keeps the page as it has looked
since the move to Vuetify 4. The typography classes set no color. They take
their font from `--v-font-body` and `--v-font-heading`, so a project with a font
of its own sets those variables, not a `font-family` on the root element.

One fix can break a component. `vuetify/no-deprecated-events` rewrites `@input`
on a text field to `@update:model-value`. A handler written for the native
event, which reads `event.target`, then gets the value instead: keep `@input`
there, with a comment that turns the rule off for that line.

A component is parsed by its `lang`: `<script lang="ts">` as TypeScript, a plain
`<script>` as JavaScript. ESLint picks rules by file name, though, and cannot
tell the two apart. So `vueConfig` gives every component only the
typescript-eslint rules that report TypeScript syntax, which change nothing in
JavaScript, and leaves `no-undef`, `no-unused-vars` and the `import-x` rules on.
On a TypeScript component `no-unused-vars` is then sometimes wrong: it reports
the parameter names in a function type. `typescriptComponents(files)` lints
components as `.ts` files are. Spread it after `vueConfig`, with the globs of
the converted components, or with no argument when all of them are:

```js
import vueConfig, { typescriptComponents } from "./cfg/eslint.config.vue.js";

export default [
    ...baseConfig,
    ...webConfig,
    ...vueConfig,
    ...typescriptComponents(["frontend/src/components/admin/**/*.vue"]),
];
```

The update merges node packages into both of the project's `package.json` files:

- The root one gets the ESLint plugins, because the root config loads them. bun
  installs a `vuetify` beside `eslint-plugin-vuetify`, which needs one to load.
  `frontend/` still builds with its own.
- `frontend/package.json` gets `vue` and `vuetify` as dependencies, and `vite`,
  `@vitejs/plugin-vue` and `vite-plugin-vuetify` as dev dependencies. A spec of
  the project's with a higher floor stays. The project adds the rest, such as
  pinia or vue-router, itself.

File name case, `unicorn/no-null`, the import alias and its resolver, and style
rules are the project's to set in its own `eslint.config.js`. Options it sets on
`no-unused-vars` go on `@typescript-eslint/no-unused-vars` too, which replaces
it in TypeScript.

### API types

`api_types` generates TypeScript types for what the backend answers, from its
OpenAPI schema, with [typed-openapi](https://github.com/astahmer/typed-openapi).
The project supplies the command that prints the schema, as JSON or YAML, in
`pyproject.toml`:

```toml
[tool.devenv.api-types]
schema-command = "bin/pm spectacular --format openapi-json"
committed = false  # default true
```

The command runs from the project root and without a shell. The one above is for
Django with drf-spectacular. For FastAPI, write a script that prints
`json.dumps(app.openapi())`, such as `bin/api-schema.py`, and run it with
`uv run bin/api-schema.py`. The command's warnings are shown only when it or the
generator fails. To see them, run the command by hand.

`make build-api-types` writes the types to `frontend/src/api-schema.ts`. Import
them from there; `EndpointByMethod` maps each method and path to its parameters
and responses:

```ts
import type { EndpointByMethod } from "./api-schema";

type Rows = EndpointByMethod["get"]["/api/rows"]["responses"][200];
```

`make lint-api-types` checks them. `make lint` includes it, and
`make typecheck-frontend`, `test-frontend` and `build-frontend` run it first.
What it does depends on `committed`:

- `true`: the file is in git, so a build without Python, such as a frontend
  stage in a Dockerfile, has it. The check fails if the file is missing or
  stale. Run `make build-api-types` and commit it after changing the API.
- `false`: the file is a build product, and the check updates it. Add
  `frontend/src/api-schema.ts` to the project's `.gitignore`.

Nothing lints or formats the generated file. The types have two limits: they do
not mark `readOnly` properties, and they leave out endpoints that the schema
marks deprecated.

### The browser floor

`web` installs `.browserslistrc`, the oldest browsers a project's web code must
run on. The project owns it: an update installs the default, Codex's floor, only
where the file is missing, so set it to what the project supports. The build,
the lint and the lint's fixes follow it:

- `eslint-plugin-compat` reads it for every `.js` file.
- `browserFloor(files)`, from `cfg/eslint.config.web.js`, holds the files a
  browser runs to it. Newer APIs that `compat` misses, such as
  `Promise.withResolvers()` or the regex `v` flag, become errors, and the rules
  whose fixes would introduce them are off until the floor has them. Spread it
  last, as above.
- `cfg/browser-floor.js` exports it as `BUILD_TARGET` for Vite's `build.target`.

`webConfig` does not call `browserFloor()`, since Node scripts may use newer
APIs. No rule forbids the newer web APIs `AbortSignal.any()`, `URL.canParse()`,
`Response.json()` and `Element.getHTML()`. The rules that recommend them are
off, but a call written by hand passes.

browserslist fails on a project with both `.browserslistrc` and a `browserslist`
key in `package.json`. The update removes the queries devenv used to put there;
remove any the project added.

### Fixing a directory that is not a project

A directory of loose scripts, such as `~/bin`, can borrow the shell and Python
fixes without becoming a devenv project:

```sh
../devenv/scripts/fix-dir.sh [--lint] [DIR]
```

It runs `bin/sh-tools.sh --fix` (or `--lint`) and then ruff, from devenv's own
`lint` group, in `DIR`, the current directory by default. Fix mode lists what
ruff cannot fix without stopping, so the format still runs; `--lint` fails on
it. Nothing is copied into `DIR`. It picks its own files and rules: a
`.shellignore` as above, and a ruff config such as this `.ruff.toml`, which
takes devenv's rules and loosens them for scripts:

```toml
extend = "~/Code/devenv/pyproject.toml"
# The oldest python3 that runs these scripts. devenv's own target is newer.
target-version = "py312"

[lint]
extend-ignore = ["D103", "T201"]
```

Without one, ruff uses its defaults.

### Shell scripts

`make fix-sh` and `make lint-sh` run shellharden, shfmt and (lint only)
shellcheck over every `*.sh` file and every extensionless file with a sh or bash
shebang, such as `bin/pm`. Every script in `bin/` runs under macOS's stock bash
3.2.

A lint or fix tool that is not installed is skipped with
`skipped: <tool> not installed (brew install <tool>)` on stderr, so a missing
tool is visible rather than a silent pass. In CI (`CI` set, as GitHub Actions
sets it) a missing tool fails instead, so a green run means every tool ran; see
[GitHub Actions](#github-actions) for installing them there.

To skip some scripts, list patterns in a `.shellignore` file at the project
root, one per line:

- Blank lines and lines starting with `#` are ignored.
- A pattern without a `/` matches a file or directory name at any depth, like
  `node_modules` or `*_old.sh`.
- A pattern with a `/` is anchored to the project root. `scripts/vendor` skips
  `./scripts/vendor` but not `./lib/scripts/vendor`. A leading `./` or `/` and a
  trailing `/` are stripped.
- `*`, `?` and `[...]` are glob characters. In a pattern with a `/`, `*` also
  matches `/`, so `scripts/*_old.sh` skips `scripts/sub/x_old.sh` too.
- A leading `!` re-includes what the other patterns skip. The order of lines
  does not matter.

Skipped directories are never searched. As with `.gitignore`, a file inside a
skipped directory cannot be re-included: `!.github/scripts` does nothing while
`.github` is skipped. Re-include the directory itself instead.

devenv seeds `.shellignore` with `.*` (hidden files and directories) and
`node_modules`, and `make update-devenv` adds those two lines back if they are
removed. To lint a hidden directory such as `.github`, keep them and add a
negation:

```text
.*
!.github
node_modules
```

The docker and django scripts find Dockerfiles and templates with the same
rules, through `bin/find-files.sh`.

### Docs

The docs feature builds `docs/` with [Zensical](https://zensical.org):
`make docs` builds the site into `site/` with `--strict`, and `make docs-server`
serves it. Its `zensical.toml` turns on admonitions (`!!! note`, and `??? note`
to collapse one) and GitHub-style callouts (`> [!NOTE]`, `[!TIP]`,
`[!IMPORTANT]`, `[!WARNING]` and `[!CAUTION]`), which Zensical renders as
admonitions and GitHub as alerts. A page that GitHub shows too, such as a README
that is also the site's index, should use only callouts.

> [!NOTE]
>
> Leave a bare `>` line after a callout's marker:
>
> ```markdown
> > [!TIP]
> >
> > The text of the tip.
> ```
>
> Without it, `make fix` joins the text onto the marker line, because Prettier
> wraps Markdown with `proseWrap: "always"`. GitHub then shows a plain quote
> that starts with a literal `[!TIP]`, and Zensical an admonition whose title is
> the whole text.

`NEWS.md` wraps each `💥 Breaking Changes` section's items in a `> [!WARNING]`,
each `🗑️ Deprecated` section's in a `> [!NOTE]` and a yanked release's body in a
`> [!CAUTION]`, all in that form. A change to the required Python version is a
breaking change. devenv's `scripts/news_normalize.py` adds the callouts to an
existing `NEWS.md` and moves Python requirement items to Breaking Changes.

Set `site_name` in `zensical.toml`, since Zensical does not build without it.
Only a new or converted project gets a starter that has it.

uv runs Zensical from the `docs` dependency group in `pyproject.toml`. A project
without the `python` feature gets a `pyproject.toml` that holds only that group:
it has no `[project]` table, so it is not a package. Commit it and the `uv.lock`
that the first `make docs` writes. uv warns that it found no `requires-python`
and takes the running Python's version, so `uv.lock` changes when that moves to
a new minor version. Adding `python` later merges its settings into the same
file, and you fill in `[project]` yourself.

### Other scripts

These are copied but run by hand:

- `uv run bin/hub_prune_stale.py NAMESPACE/REPO [--execute]` (docker) deletes
  stale Docker Hub tags.
- `bin/docker-tag-latest.sh` and `bin/docker-compose-exit.sh` (docker) say how
  to run them in their first lines.
- `bin/cleanup-pypi-alpha.sh` (python) deletes PyPI pre-releases.
- `make uml` (python) writes class diagrams to `test-results/uml/`.
- `make prune-branches` (common) deletes local git branches but `main`,
  `master`, `develop`, `pre-release` and any checked out in a worktree (`*` and
  `+` in `git branch`). To keep others, list them in a `.keep-branches` file at
  the project root, one per line. Blank lines and `#` comments are ignored, and
  globs work: `release/*`. Unmerged branches are kept unless
  `PRUNE_BRANCHES_FLAGS=-f`; `-n` only lists.

## Customization

### Overriding build and publish

Makefiles use `target::` double colons so every included target of the same name
runs. To add a step to the build, define another `build::` in the project
`Makefile` or its own `cfg/<project>.mk`. With django or frontend that is the
only way, since they add to `build::` themselves.

To replace python's `build` or `publish` entirely, set `OVERRIDE_BUILD` or
`OVERRIDE_PUBLISH` to any non-empty value **above** the includes, because
`python.mk` reads them when it is parsed, and define your own target. The
starter `Makefile` has them commented out in the right place.

### Project makefiles

A `cfg/<project>.mk` that devenv does not ship, such as codex's `cfg/codex.mk`,
belongs to the project. devenv never copies over it. Include it before the
feature makefiles.

## Structure

The sources are:

- `copy/<feature>/` Scripts and configs copied wholesale into projects, such as
  `bin/` scripts and `cfg/*.mk`. A project's copies are replaced on every
  update, so edit them here. Only `.browserslistrc` is the project's to edit.
- `merge/<feature>/` Configs merged into projects: ignore and rc dotfiles,
  `package.json`, `pyproject-template.toml`, `pyproject-docs.toml`,
  `zensical.toml`, `.readthedocs.yaml` and `compose.yaml`. Any enabled feature
  may add to a file another feature owns; django adds djlint, django-types and
  pytest-django to `pyproject.toml`.
- `init/<feature>/` Starter files copied once into new projects. A file named
  like `eslint.config.init.js` is installed as `eslint.config.js`.
- `scripts/` The update, init and merge machinery.
- The retirement lists below.

This repo dogfoods itself: its root `bin/`, `cfg/` (except `cfg/devenv.mk`),
dotfiles, `package.json` and `pyproject.toml` are update output.

## Retiring things

Merges only add, so removing something devenv used to ship needs a retirement
entry. `make update-devenv` then removes it from each project:

- `remove_files.txt`: files to delete. Each deletion is printed.
- `remove_node_packages.txt`: node packages to drop from every dependency
  section of `package.json`.
- `remove_dotfile_lines.txt`: lines to drop from every merged dotfile.
- `merge/<feature>/<stem>.remove<ext>`: values to drop from what
  `merge/<feature>/<stem><ext>` merges, in the same format and at the same key
  paths. A list there names the values to drop from the array, comma list, YAML
  list or `&&` script at that path; a table or object emptied this way is
  removed. An empty TOML table drops the whole table at its key path. A TOML or
  YAML scalar swaps a project's equal value for the template's current one, or
  drops it when the template has none, and an object under a `package.json`
  script swaps each command it names for its value in place. A retired TOML or
  `package.json` array item stays where an enabled feature's template still
  ships it, so a value that moved to another feature leaves only the projects
  without it. So does a package in `remove_node_packages.txt`. Examples:
  `merge/python/pyproject-template.remove.toml`,
  `merge/node_root/package.remove.json`, `merge/frontend/package.remove.json`,
  `merge/docs/zensical.remove.toml` and `merge/docs/.readthedocs.remove.yaml`.

In the three `.txt` lists, blank lines and `#` lines are skipped, and a
`# since X.Y.Z` line marks the entries below it as retired in devenv X.Y.Z. A
project stamped with that version or later already had them applied, so they are
skipped there, and the project may keep a file of its own by a retired name.
When you add an entry, bump devenv's version in `pyproject.toml`, add a
`NEWS.md` section, and put the entry under a `# since` line for the new version.
Once every project is stamped past a version, the entries up to it can be
deleted.

## Developing devenv

```sh
make install
make fix lint test
```

devenv's own `.github/workflows/ci.yml` runs lint and the tests and then checks
that `make update-devenv UPDATE_DEVENV_FLAGS=--no-update-deps` changes nothing
in the repo, so the dogfooded outputs cannot drift from their sources. It is not
a feature, so no project gets it. `tests/test_pipeline.py` runs the whole update
twice on scratch projects and requires the second run to change nothing.

## GitHub Actions

The `ci` feature copies these CI building blocks into a project. They are
overwritten on every update, so edit them here, not in the project. It needs the
`python` feature, `jq` and `gh` on the runner, and a Dockerfile whose CI stage
has `WORKDIR /app` (see `merge/ci/compose.yaml`) and the lint tools that the
`bin/` scripts run: shellcheck, shellharden and shfmt (common), hadolint and
dockerfmt (docker), and actionlint (ci). `compose.yaml` passes the runner's `CI`
into the container, so a missing tool fails `make lint`. This copies the latest
of each into the CI stage, as the dev machines run brew's latest:

```dockerfile
# Lint tools devenv's bin/ scripts run, unpinned on purpose.
COPY --from=koalaman/shellcheck:stable /bin/shellcheck /usr/local/bin/
COPY --from=mvdan/shfmt:latest /bin/shfmt /usr/local/bin/
COPY --from=hadolint/hadolint:latest /bin/hadolint /usr/local/bin/
COPY --from=rhysd/actionlint:latest /usr/local/bin/actionlint /usr/local/bin/
COPY --from=ghcr.io/reteps/dockerfmt:latest /ko-app/dockerfmt /usr/local/bin/
ADD https://github.com/anordal/shellharden/releases/latest/download/shellharden-x86_64-unknown-linux-musl.tar.gz /tmp/shellharden.tar.gz
RUN tar -xzf /tmp/shellharden.tar.gz -C /usr/local/bin shellharden && rm /tmp/shellharden.tar.gz
```

The binaries are static, so any base image takes them. The shellharden asset is
x86_64, as `ubuntu-latest` is; a CI stage built for arm64 picks the `aarch64`
asset instead. If apt installs shellcheck in the CI stage, drop it for the copy,
whose version matches the dev machines.

- `.github/workflows/devenv-check.yml`: a reusable workflow with these jobs:
    - A gate. It runs `bin/release-tag.sh preflight`. On a main push it reuses
      the `python-dist` of an earlier run that passed on the same git tree. Any
      failure to read the tree, list artifacts, parse the list or download the
      dist prints a warning and falls back to a full lint, test and build.
    - One job that builds the CI image with the registry cache and pushes it by
      digest to `ghcr.io/<repo>-ci`. A companion job prunes old untagged images.
    - A fail-fast matrix of lint, test and build, where every combo pulls that
      image.
    - The `Lint, Test & Build Dist` aggregator, which is the required check.

    The gate reads the project's settings, below. The workflow's inputs are only
    `release-preflight` and `retention-days`. Its outputs `deploy`, `release`,
    `version`, `final` and `docker` are the only trigger logic that later jobs
    need; `dist_found`, `source_run_id` and `tree` describe a reused dist.

    A pull request into develop runs the checks only from `pre-release` or from
    a version branch, `v` and a digit such as `v1.2.3`. Any other pull request
    into develop skips the gate, and GitHub counts the skipped required check as
    passing.

    Job timeouts are fixed: gate 10 minutes, image 45, prune 10, each check
    combo 30 and the aggregator 5.

- `.github/workflows/devenv-release.yml`: a reusable workflow that tags the
  release, creates the GitHub Release from NEWS.md and merges main into develop.
  Given its optional `discord-webhook` secret, a second job then posts a final
  release's NEWS.md section to that Discord channel, as a card linked to the
  GitHub Release. It posts only after the run that created the GitHub Release,
  so re-running a finished release never posts again, and "Re-run failed jobs"
  retries a failed post alone. Only that job's post step sees the webhook.
  `bin/release-tag.sh --dry-run announce` prints the latest release's card
  without posting it.
- `bin/release-tag.sh`, the release steps both workflows run, and the
  `bin/release_info.py` and `bin/release_discord.py` it calls.
  `bin/release-tag.sh --help` lists the steps.
- `.github/workflows/devenv-docker.yml`,
  `.github/workflows/devenv-docker-hub.yml` and `bin/docker-release.sh`: the
  Docker release, below.
- `bin/ci_config.py`, which reads the project's settings for the gate.
- `.github/actions/devenv-ci-container`: pulls the CI image by digest and starts
  the CI container.
- `.github/actions/devenv-lint-tools`: installs the latest lint tools with
  Homebrew and puts them on `PATH`, on ubuntu runners (where Homebrew is
  installed but not on `PATH`) and on macOS. Its `tools` input defaults to all
  six; a project that owns its `ci.yml` and lints on the runner passes fewer.
- `.github/actions/devenv-pypi`: publishes `python-dist` to PyPI. Given a
  `token`, it uploads with that API token. Without one, it uses PyPI trusted
  publishing: GitHub Actions gives the job a short-lived identity token, and
  PyPI exchanges it for an upload token. For that, the job must grant
  `id-token: write` and must be in the project's own `ci.yml`, because PyPI
  refuses trusted publishing from inside a reusable workflow. Register `ci.yml`
  as the project's GitHub publisher on PyPI.

Third-party actions are pinned by commit SHA with the release as a comment
(`uses: actions/checkout@<sha> # v7.0.1`). Bump them here, and change every use
of an action together; a test requires one pin per action.

The `gha_std` feature, which also needs `ci`, copies in the standard `ci.yml`,
which every `ci` project runs. It runs `devenv-check`, then `devenv-docker`,
then PyPI beside `devenv-docker-hub`, then `devenv-release`. It passes
`secrets.PYPI_TOKEN` to `devenv-pypi`, so deleting that secret switches the
project to trusted publishing. It passes `secrets.DISCORD_RELEASES_WEBHOOK` to
`devenv-release`, so a project announces its final releases once that secret
holds a Discord webhook URL (channel settings, Integrations, Webhooks):
`gh secret set DISCORD_RELEASES_WEBHOOK --repo OWNER/REPO`. Without it nothing
is announced. Its required check is `CI / Lint, Test & Build Dist`. A newer push
cancels a pull request's run, but a main run that has started always finishes,
so a release is never cut between the PyPI upload and the tag.

### Project CI settings

What differs per project goes in `[tool.devenv.ci]` in `pyproject.toml`, never
in `ci.yml`. The gate reads it with `bin/ci_config.py`, and `make lint` checks
it, so a typo fails the lint and not a release. Every key is optional. Without
the table a project gets Lint, Test and Build Dist in an image of the
Dockerfile's last stage on `ubuntu-latest`, and no Docker release:

```toml
[tool.devenv.ci]
target = "codex-ci"  # the CI image's Dockerfile stage; "" is the last
container = true  # false runs the checks natively on the runner
runner = "ubuntu-latest"  # the runner of the check jobs
docker-release = true  # release the last stage to ghcr.io; needs target

# One parallel check job each, replacing the default three.
[[tool.devenv.ci.check]]
name = "Test Python"  # the job name
make = "django-check test-python"  # the make targets it runs
junit = true  # publish test-results/pytest
dist = false  # upload dist/ as python-dist; exactly one
```

Projects that cannot run in a Linux container (wpls needs macOS) set
`container = false` and `runner = "macos-latest"`. Then no image is built, and
each check runs `make install` and its targets directly on that runner. A check
that runs lint first installs the lint tools with brew.

### The Docker release

With `docker-release = true`, a deploy run (a main push, or a `pre-release` pull
request into develop) releases the Dockerfile's last stage to
`ghcr.io/<owner>/<repo>`, and only then publishes to PyPI, since a PyPI version
can never be replaced. `docker-release` needs a `target`, the CI stage, so that
the release image is not the CI image. Without it the `Docker` and `Docker Hub`
jobs show as skipped.

- `devenv-docker.yml` builds amd64 and arm64 natively from `python-dist`, pushes
  `<version>-<arch>`, then joins them into one index tagged `<version>`, and
  `latest` for a final version. The Dockerfile takes two build args: `VERSION`,
  the version, and `WHEEL`, the wheel's file name in `dist/`.
- `devenv-docker-hub.yml` mirrors a final release to `docker.io/<owner>/<repo>`
  as `<version>` and `latest`, beside the PyPI upload, so a failure there holds
  back only the release. It builds the project's `hub.Dockerfile`, which is
  `FROM` the ghcr.io image, takes the build arg `VERSION` and is the one place
  that says what the mirror is. Keep it free of `RUN`: buildx then writes a new
  image config over the same layers, with no QEMU. The standard `ci.yml` passes
  it `secrets.DOCKER_USER` and `secrets.DOCKER_PASS`; its steps skip without the
  password, so deleting `DOCKER_PASS` ends the mirror.
- `bin/docker-release.sh` writes both indexes, each annotated with every
  `org.opencontainers.image.*` label of its amd64 image, so the Dockerfile's
  `LABEL`s say them once. `bin/docker-release.sh --dry-run manifest` with
  `IMAGE` and `VERSION` set prints the index it would push.

A skipped Docker job lets PyPI and the release run only when the project
switched it off: `docker-release` is off, or for the mirror the version is a
pre-release. A failed or cancelled one never does.

No project needs to own its `ci.yml`. One that must anyway drops `gha_std` and
composes the same blocks the way the standard `ci.yml` does: later jobs
`needs: ci` and read its outputs under `!cancelled()` and an explicit
`needs.X.result`, the PyPI job grants `id-token: write` and runs in `ci.yml`
itself, and secrets go by name, never `secrets: inherit`.

The repository variable `RELEASE_AUTOMATION=off` turns off the preflight and the
release job.
