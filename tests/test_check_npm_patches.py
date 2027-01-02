"""copy/node/bin/check-npm-patches.py, and the update script that runs it."""

import json
import subprocess
import sys
lazy from pathlib import Path

import pytest

from tests.bin_project import COPY, FAIL_EXIT
lazy from tests.bin_project import Project

_SCRIPT = COPY / "node" / "bin" / "check-npm-patches.py"


def _check(
    folder: Path, patched: list[str], installed: dict[str, str]
) -> subprocess.CompletedProcess[str]:
    """Run the check in a folder with these patches and packages."""
    patches = {key: f"patches/{key}.patch" for key in patched}
    package_json = {"patchedDependencies": patches} if patches else {}
    (folder / "package.json").write_text(json.dumps(package_json))
    for name, version in installed.items():
        package = folder / "node_modules" / name
        package.mkdir(parents=True)
        manifest = json.dumps({"name": name, "version": version})
        (package / "package.json").write_text(manifest)
    return subprocess.run(  # noqa: S603
        [sys.executable, str(_SCRIPT)],
        check=False,
        capture_output=True,
        cwd=folder,
        text=True,
    )


@pytest.mark.parametrize(
    "patched",
    [[], ["plain@1.2.3", "@scope/name@4.5.6"]],
    ids=["no-patches", "matching"],
)
def test_passes_without_output(tmp_path: Path, patched: list[str]) -> None:
    """Patches for the installed versions, or none, leave nothing to say."""
    result = _check(tmp_path, patched, {"plain": "1.2.3", "@scope/name": "4.5.6"})

    assert (result.returncode, result.stdout, result.stderr) == (0, "", "")


@pytest.mark.parametrize("name", ["plain", "@scope/name"])
def test_another_version_fails(tmp_path: Path, name: str) -> None:
    """It names both versions and says what to do."""
    result = _check(tmp_path, [f"{name}@1.2.3"], {name: "1.3.0"})

    assert result.returncode == 1
    assert result.stderr == (
        f"ERROR: {name} 1.3.0 is installed without its patch, which is for 1.2.3."
        " Rename the patch file and its patchedDependencies key to 1.3.0 and run"
        " `bun install`. If the patch no longer fits, delete both and make it again"
        f" with `bun patch {name}`.\n"
    )


def test_a_package_that_is_not_installed_fails(tmp_path: Path) -> None:
    """Its patch does nothing either."""
    result = _check(tmp_path, ["plain@1.2.3"], {})

    assert result.returncode == 1
    assert result.stderr == (
        "ERROR: plain is not installed, but package.json has a patch for 1.2.3. If"
        " nothing needs the package, delete the patch file and its"
        " patchedDependencies key.\n"
    )


def test_every_stale_patch_is_named(tmp_path: Path) -> None:
    """Each stale patch gets a line of its own, and a good one gets none."""
    patched = ["one@1.0.0", "two@1.0.0", "three@1.0.0"]
    installed = {"one": "2.0.0", "two": "1.0.0", "three": "3.0.0"}

    result = _check(tmp_path, patched, installed)

    assert result.returncode == 1
    assert [line.split()[1] for line in result.stderr.splitlines()] == ["one", "three"]


@pytest.mark.parametrize("status", [0, FAIL_EXIT])
def test_the_update_script_checks_its_folder_last(
    project: Project, status: int
) -> None:
    """update-frontend runs it from frontend/. A stale patch fails the update."""
    project.install("node/update-deps-node.sh")
    project.fake("bun", "uv")
    frontend = project.root / "frontend"
    frontend.mkdir()

    result = project.run(
        "/bin/sh",
        "-c",
        "cd frontend && ../bin/update-deps-node.sh",
        FAKE_FAIL="--no-project",
        FAKE_FAIL_STATUS=str(status),
    )

    assert result.returncode == status, result.stderr
    assert [(call["tool"], call["argv"]) for call in project.calls()] == [
        ("bun", ["update"]),
        ("bun", ["outdated"]),
        ("uv", ["run", "--no-project", "../bin/check-npm-patches.py"]),
    ]
    assert {call["cwd"] for call in project.calls()} == {str(frontend)}
