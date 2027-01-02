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
# TypeScript 7 checks them, as a frontend's tsc does. `typescript` itself stays
# at 6 for ESLint's plugins, which need the JavaScript API that 7 lacks.
.PHONY: typecheck-js
## Type-check the JavaScript that devenv ships
## @category Lint
typecheck-js:
	node_modules/typescript-7/bin/tsc

lint:: typecheck-js
