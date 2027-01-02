#!/usr/bin/env bash
# Update bun dependencies
set -euo pipefail
bin=$(dirname "${BASH_SOURCE[0]}")
bun update
bun outdated || true
uv run --no-project "$bin/check-npm-patches.py"
