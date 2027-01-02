#!/usr/bin/env python3
"""
Check that this folder's npm patches are for the versions installed.

bun applies a patch to the one version that its patchedDependencies key names.
`bun update` keeps a patched package at that version, but once package.json asks
for a newer one, bun installs it without the patch and only warns. This compares
each key in ./package.json with the version in ./node_modules, and fails when
they differ. bin/update-deps-node.sh runs it last.

Standard library only.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Iterator


def find_stale_patches(folder: Path) -> Iterator[str]:
    """Yield a message for each patch that is not for the installed version."""
    package_json = json.loads((folder / "package.json").read_bytes())
    for key in package_json.get("patchedDependencies", {}):
        # The last @, because a scoped name starts with one.
        name, _, patched = key.rpartition("@")
        manifest = folder / "node_modules" / name / "package.json"
        try:
            installed = json.loads(manifest.read_bytes())["version"]
        except FileNotFoundError:
            yield (
                f"{name} is not installed, but package.json has a patch for"
                f" {patched}. If nothing needs the package, delete the patch file"
                " and its patchedDependencies key."
            )
            continue
        if installed != patched:
            yield (
                f"{name} {installed} is installed without its patch, which is for"
                f" {patched}. Rename the patch file and its patchedDependencies key"
                f" to {installed} and run `bun install`. If the patch no longer"
                f" fits, delete both and make it again with `bun patch {name}`."
            )


def main() -> None:
    """Print each stale patch, and fail if there is one."""
    if messages := [f"ERROR: {text}" for text in find_stale_patches(Path())]:
        sys.exit("\n".join(messages))


if __name__ == "__main__":
    main()
