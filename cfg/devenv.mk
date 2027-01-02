.PHONY: fix
## Fix lint errors
## @category Fix
fix::
	uvx mbake@latest format copy/*/cfg/*.mk

.PHONY: lint
## Lint
## @category Lint
lint::
	uvx mbake@latest validate copy/*/cfg/*.mk

# The shipped .js files import each other as if each copy/<feature> were the root
# of one project, which is what rootDirs in tsconfig.json tells tsc.
.PHONY: typecheck-js
## Type-check the JavaScript that devenv ships
## @category Lint
typecheck-js:
	bun run tsc

lint:: typecheck-js
