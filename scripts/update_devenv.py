#!/usr/bin/env python3
# /// script
# requires-python = ">=3.15"
# dependencies = [
#   "mbake~=1.5.0",
#   "packaging>=26.0",
#   "ruamel.yaml~=0.19.1",
#   "semver~=3.1",
#   "tomlkit~=0.15",
# ]
# ///
"""
Update a project by merging devenv templates and copying feature files.

Main orchestrator that:
1. Deletes obsolete files listed in remove_files.txt
2. Merges dotfiles from merge/<feature>/
3. Copies files from copy/<feature>/, deletes the unchanged files and
   merged configs of features the project does not enable, and stops a
   running eslint_d
4. Merges config files (package.json, YAML, TOML)
5. Installs merged node dependencies, at the root and in frontend/, and
   formats the merged files
6. Stamps the project with devenv's version in .devenv-version

Retirements that the project's stamp says it already had are skipped, and
devenv's NEWS since that version is printed.

Run it with `make update-devenv`, which sets the DEVENV_<FEATURE> flags from
the cfg/*.mk files the project Makefile includes. Those includes count on
their own too, so a cfg/<feature>.mk too old to export its flag still gets
its feature updated.
"""

import argparse
import re
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Final
lazy from collections.abc import Callable, Collection, Sequence

import merge_package_json
import merge_toml
import merge_yaml
from _devenv_common import (
    FEATURES,
    STAMP_FILE,
    devenv_version,
    exit_on_unmet_requirements,
    get_devenv_src,
    get_enabled_features,
    git_status,
    missing_tools,
    parse_version,
    read_lines,
    read_stamp,
    report_counts,
    run,
)
from _makefiles import format_makefiles, included_features
from copy_files import copy_files, delete_disabled_files, is_devenv_copy
from merge_dotfiles import (
    merge_dotfiles,
    read_retired_lines,
)
lazy from _devenv_common import Version

NO_FEATURES = (
    "devenv: no DEVENV_<FEATURE> flags are set. Run `make update-devenv`, "
    "which sets them from the cfg/*.mk files the Makefile includes."
)
NODE_TOOLS = ("bun", "bunx")
_NEWS_HEADING_RE = re.compile(r"## v(?P<version>\d+(?:\.\d+)*)")


def enabled_features(pd: Path) -> list[str]:
    """Return the features flagged in the environment or included by the Makefile."""
    enabled = {*get_enabled_features(), *included_features(pd / "Makefile")}
    return [feature for feature in FEATURES if feature in enabled]


def delete_files(devenv_src: Path, stamp: Version | None = None) -> None:
    """Delete the files remove_files.txt retired after the stamp, naming each."""
    for entry in read_lines(devenv_src / "remove_files.txt", stamp):
        path = Path(entry)
        if path.is_file():
            path.unlink()
            print(f"Deleted retired {path}")  # noqa: T201


@dataclass(frozen=True, slots=True)
class ConfigMerge:
    """A config file that devenv merges into the project."""

    feature: str  # the feature that owns the file
    merger: Callable[[Sequence[str]], None]  # a merger module's CLI main
    template: str  # path under merge/<feature>/
    output: str  # path in the project
    # (flag, path under devenv) pairs, passed when devenv ships the path
    options: tuple[tuple[str, str], ...] = ()
    # a feature whose own merge of output takes this one's place
    unless: str = ""

    def applies(self, features: Collection[str]) -> bool:
        """Return whether a project with these features gets this merge."""
        return self.feature in features and self.unless not in features


def retirement_sibling(template: Path) -> Path:
    """
    Return the file that retires values from what template merges.

    merge/<feature>/<stem><ext> pairs with merge/<feature>/<stem>.remove<ext>,
    in the same format, listing values to drop at the same key paths.
    """
    return template.with_name(f"{template.stem}.remove{template.suffix}")


CONFIG_MERGES: Final = (
    ConfigMerge(
        "node_root",
        merge_package_json.main,
        "package.json",
        "package.json",
        (("--remove", "remove_node_packages.txt"),),
    ),
    # The app's own packages. The root package.json above holds the lint plugins.
    ConfigMerge(
        "vue",
        merge_package_json.main,
        "frontend/package.json",
        "frontend/package.json",
    ),
    ConfigMerge("docs", merge_yaml.main, ".readthedocs.yaml", ".readthedocs.yaml"),
    ConfigMerge("docs", merge_toml.main, "zensical.toml", "zensical.toml"),
    ConfigMerge("python", merge_toml.main, "pyproject-template.toml", "pyproject.toml"),
    # Without python, docs brings only the dependency group `make docs` runs. With
    # it, python's merge reads docs' pyproject-template.toml, which holds the group.
    ConfigMerge(
        "docs",
        merge_toml.main,
        "pyproject-docs.toml",
        "pyproject.toml",
        unless="python",
    ),
    ConfigMerge("ci", merge_yaml.main, "compose.yaml", "compose.yaml"),
)


def _narrowed(path: Path, stamp: Version | None, tmp: Path) -> Path:
    """Return a .txt retirement list cut down to entries newer than stamp."""
    if path.suffix != ".txt" or stamp is None:
        return path
    narrowed = tmp / path.name
    narrowed.write_text("".join(f"{entry}\n" for entry in read_lines(path, stamp)))
    return narrowed


def _templates(devenv_src: Path, features: list[str], merge: ConfigMerge) -> list[Path]:
    """Return merge's template from its own feature, then from the others."""
    owners = [merge.feature, *(f for f in features if f != merge.feature)]
    return [
        path
        for feature in owners
        if (path := devenv_src / "merge" / feature / merge.template).is_file()
    ]


def merge_config(
    devenv_src: Path,
    pd: Path,
    features: list[str],
    merge: ConfigMerge,
    stamp: Version | None = None,
) -> Path | None:
    """
    Merge one config file with its merger's CLI, in process.

    The owning feature's template goes first, then the same template from
    any other enabled feature (django adds djlint to pyproject.toml), then
    the project's own file, so its values win. Returns the output if merged.

    A new file starts as a copy of the last template, so the mergers, which
    keep a retired value that any file but the last still gives, see every
    template.
    """
    sources = _templates(devenv_src, features, merge)
    if not sources:
        return None
    retirements = [
        arg
        for template in sources
        if (sibling := retirement_sibling(template)).is_file()
        for arg in ("--remove-values", str(sibling))
    ]
    output = pd / merge.output
    if not output.is_file():
        output.parent.mkdir(parents=True, exist_ok=True)
        sources[-1].copy(output)
    sources.append(output)
    with TemporaryDirectory() as tmp:
        options = [
            arg
            for flag, rel in merge.options
            if (devenv_src / rel).is_file()
            for arg in (flag, str(_narrowed(devenv_src / rel, stamp, Path(tmp))))
        ]
        merge.merger([*map(str, sources), "-o", str(output), *options, *retirements])
    return output


def merge_configs(
    devenv_src: Path, pd: Path, features: list[str], stamp: Version | None = None
) -> list[Path]:
    """Merge each enabled feature's config templates into the project."""
    return [
        output
        for merge in CONFIG_MERGES
        if merge.applies(features)
        and (output := merge_config(devenv_src, pd, features, merge, stamp))
    ]


def delete_disabled_configs(devenv_src: Path, pd: Path, features: list[str]) -> None:
    """
    Delete each merged file that only a disabled feature brought.

    As with the files delete_disabled_files deletes, only one identical to
    devenv's template goes, and a file an enabled feature merges stays.
    """
    kept = {merge.output for merge in CONFIG_MERGES if merge.applies(features)}
    for merge in CONFIG_MERGES:
        template = devenv_src / "merge" / merge.feature / merge.template
        output = pd / merge.output
        if merge.output not in kept and is_devenv_copy(template, output):
            output.unlink()
            print(f"Deleted {merge.output}: feature {merge.feature} is off")  # noqa: T201


def format_merged(pd: Path, merged: list[Path]) -> None:
    """Install merged node dependencies and format the merged files."""
    if not merged:
        return
    if not Path("package.json").is_file():
        print("Not formatting merged files: no package.json for eslint and prettier.")  # noqa: T201
        return
    # `bun install` syncs the lockfile with whatever the merge added or
    # changed, but leaves the merged specs alone.
    run(["bun", "install"])
    for path in merged:
        if path.name == "package.json" and path.parent != pd:
            run(["bun", "install"], cwd=path.parent)
    names = [str(path.relative_to(pd)) for path in merged]
    eslint = subprocess.run(  # noqa: S603
        ["bunx", "eslint", "--cache", "--fix", *names],  # noqa: S607
        check=False,
    )
    if eslint.returncode:
        print(  # noqa: T201
            "devenv: eslint could not fix everything above; continuing.",
            file=sys.stderr,
        )
    run(["bunx", "prettier", "--write", *names])


def print_news_since(devenv_src: Path, stamp: Version | None) -> None:
    """Print the sections of devenv's NEWS.md newer than the project's stamp."""
    news = devenv_src / "NEWS.md"
    if stamp is None or not news.is_file():
        return
    newer = [
        section
        for section in re.split(r"(?m)^(?=## v)", news.read_text())
        if (match := _NEWS_HEADING_RE.prefixmatch(section))
        and parse_version(match["version"]) > stamp
    ]
    if newer:
        print("\ndevenv changes since this project's last update:\n")  # noqa: T201
        print("".join(newer).rstrip())  # noqa: T201


def main(*, update_deps: bool = True) -> None:
    """Run the full devenv update pipeline."""
    devenv_src = get_devenv_src()
    pd = Path.cwd()
    features = enabled_features(pd)
    if not features:
        sys.exit(NO_FEATURES)
    exit_on_unmet_requirements(features)
    uses_node = "node" in features or (pd / "package.json").is_file()
    if uses_node and (missing := missing_tools(NODE_TOOLS)):
        sys.exit(f"devenv: install {' and '.join(missing)} first: brew install bun")

    stamp = read_stamp(pd)
    delete_files(devenv_src, stamp)

    created, skipped, merged, _dotfile_paths = merge_dotfiles(
        devenv_src / "merge", pd, features, read_retired_lines(devenv_src, stamp)
    )
    report_counts("Merged dotfiles", created=created, skipped=skipped, merged=merged)

    copied, file_skipped, _copied_paths = copy_files(devenv_src / "copy", pd, features)
    report_counts("Copied files", copied=copied, skipped=file_skipped)
    delete_disabled_files(devenv_src / "copy", pd, features)
    delete_disabled_configs(devenv_src, pd, features)

    # Sort ignore files with the sort-ignore.sh just copied, not the
    # project's old one.
    if (pd / "bin" / "sort-ignore.sh").is_file():
        run(["bin/sort-ignore.sh"])
    # A running eslint_d keeps the ESLint config it loaded, so the project's
    # next `make fix` would lint with the old one. The node feature ships
    # kill-eslint_d.sh; it copes with no node_modules and no daemon.
    if (pd / "bin" / "kill-eslint_d.sh").is_file():
        run(["bin/kill-eslint_d.sh"])
    format_makefiles()

    # Refresh node dependency versions before merging. `bun update` rewrites
    # every spec to a caret range, so running it after the merge would clobber
    # the deliberately unbounded (>=) ranges the template reasserts.
    if update_deps and (pd / "package.json").is_file():
        run(["bun", "update"])

    merged_files = merge_configs(devenv_src, pd, features, stamp)
    format_merged(pd, merged_files)
    if version := devenv_version(devenv_src):
        (pd / STAMP_FILE).write_text(f"{version}\n")
    git_status([".*", "bin", "cfg", *merged_files])
    print_news_since(devenv_src, stamp)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Update project with devenv templates and feature files"
    )
    parser.add_argument(
        "--no-update-deps",
        action="store_true",
        help="Keep node dependency versions instead of running `bun update`",
    )
    args = parser.parse_args()
    main(update_deps=not args.no_update_deps)
