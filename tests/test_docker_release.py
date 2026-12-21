"""
copy/ci/bin/docker-release.sh against a fake docker, under each bash.

The fake answers imagetools inspect with FAKE_DOCKER_LABELS, writes a digest
named after the platform to a build's --metadata-file, and logs every call,
so nothing reaches a registry. jq is real.
"""

import json
import shutil
import sys
from typing import Any
lazy from pathlib import Path

import pytest

lazy from tests.bin_project import Project

_JQ = shutil.which("jq") or ""
pytestmark = pytest.mark.skipif(not _JQ, reason="needs jq")

_IMAGE = "ghcr.io/demo/app"
_HUB = "docker.io/demo/app"
# The script's inputs, which a caller's shell or the runner may set; the tests
# give each one where they mean to.
_SCRIPT_ENV_KEYS = (
    "DOCKER_RELEASE_DRY_RUN",
    "FINAL",
    "GITHUB_STEP_SUMMARY",
    "HUB_IMAGE",
    "VERSION",
)
_LABELS = {
    "org.opencontainers.image.title": "App",
    "org.opencontainers.image.authors": "A Person <a@example.com>",
    "org.opencontainers.image.version": "1.2.3",
    "maintainer": "not an OCI label",
}
_ANNOTATIONS = [
    "index:org.opencontainers.image.authors=A Person <a@example.com>",
    "index:org.opencontainers.image.title=App",
    "index:org.opencontainers.image.version=1.2.3",
]
_INSPECT = ["--format", "{{json .Image.Config.Labels}}"]

_FAKE_DOCKER = """#!{python}
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
with Path(os.environ["FAKE_DOCKER_LOG"]).open("a") as log:
    log.write(json.dumps(args) + "\\n")
if args[:3] == ["buildx", "imagetools", "inspect"]:
    if os.environ.get("FAKE_DOCKER_INSPECT_FAIL"):
        sys.stderr.write("ERROR: not found\\n")
        sys.exit(1)
    print(os.environ.get("FAKE_DOCKER_LABELS", "null"))
elif args[:3] == ["buildx", "imagetools", "create"]:
    sys.exit(int(os.environ.get("FAKE_DOCKER_CREATE_STATUS", "0")))
elif args[:2] == ["buildx", "build"]:
    arch = args[args.index("--platform") + 1].removeprefix("linux/")
    meta = Path(args[args.index("--metadata-file") + 1])
    meta.write_text(json.dumps({{"containerimage.digest": "sha256:" + arch}}))
else:
    sys.exit(2)
"""


@pytest.fixture
def docker(project: Project) -> Project:
    """Install the script, a fake docker and the real jq in the project."""
    project.install("ci/docker-release.sh")
    fake = project.fakebin / "docker"
    fake.write_text(_FAKE_DOCKER.format(python=sys.executable))
    fake.chmod(0o755)
    (project.fakebin / "jq").symlink_to(_JQ)
    for key in _SCRIPT_ENV_KEYS:
        project.env.pop(key, None)
    project.env["FAKE_DOCKER_LOG"] = str(project.log)
    project.env["FAKE_DOCKER_LABELS"] = json.dumps(_LABELS)
    project.env["IMAGE"] = _IMAGE
    return project


def _calls(project: Project) -> list[list[str]]:
    if not project.log.exists():
        return []
    return [json.loads(line) for line in project.log.read_text().splitlines()]


def _create(argv: list[str]) -> dict[str, Any]:
    """Split an imagetools create argv into its flags, tags and sources."""
    assert argv[:3] == ["buildx", "imagetools", "create"]
    rest = argv[3:]
    parsed: dict[str, Any] = {
        "dry_run": False,
        "annotations": [],
        "tags": [],
        "sources": [],
    }
    while rest:
        arg = rest.pop(0)
        if arg == "--dry-run":
            parsed["dry_run"] = True
        elif arg == "--annotation":
            parsed["annotations"].append(rest.pop(0))
        elif arg == "--tag":
            parsed["tags"].append(rest.pop(0))
        else:
            parsed["sources"].append(arg)
    return parsed


# ---------------------------------------------------------------------------
# manifest
# ---------------------------------------------------------------------------


def test_manifest_joins_both_arches_annotated_from_the_labels(docker: Project) -> None:
    """A final version: the index and latest, with the amd64 image's OCI labels."""
    result = docker.script("docker-release.sh", "manifest", VERSION="1.2.3")

    assert result.returncode == 0, result.stderr
    inspect, create = _calls(docker)
    assert inspect == [
        "buildx",
        "imagetools",
        "inspect",
        f"{_IMAGE}:1.2.3-amd64",
        *_INSPECT,
    ]
    assert _create(create) == {
        "dry_run": False,
        "annotations": _ANNOTATIONS,
        "tags": [f"{_IMAGE}:1.2.3", f"{_IMAGE}:latest"],
        "sources": [f"{_IMAGE}:1.2.3-amd64", f"{_IMAGE}:1.2.3-arm64"],
    }


@pytest.mark.parametrize(
    ("version", "final"),
    [("1.2.3a1", ""), ("1.2.3", "false"), ("1.2.3.dev1", "")],
)
def test_manifest_tags_latest_only_for_a_final_version(
    docker: Project, version: str, final: str
) -> None:
    """FINAL wins; unset, it is read from VERSION as release_info.py reads it."""
    result = docker.script(
        "docker-release.sh", "manifest", VERSION=version, FINAL=final
    )

    assert result.returncode == 0, result.stderr
    create = _create(_calls(docker)[-1])
    assert create["tags"] == [f"{_IMAGE}:{version}"]


@pytest.mark.parametrize("how", ["flag", "env"])
def test_manifest_dry_run_reads_and_prints_the_index(docker: Project, how: str) -> None:
    """The dry run passes --dry-run, so imagetools prints the index, unpushed."""
    args = ["--dry-run", "manifest"] if how == "flag" else ["manifest"]
    env = {"DOCKER_RELEASE_DRY_RUN": "1"} if how == "env" else {}

    result = docker.script("docker-release.sh", *args, VERSION="1.2.3", **env)

    assert result.returncode == 0, result.stderr
    assert "DRY RUN" in result.stdout
    inspect, create = _calls(docker)
    assert inspect[:3] == ["buildx", "imagetools", "inspect"]
    assert _create(create)["dry_run"] is True
    assert _create(create)["annotations"] == _ANNOTATIONS


def test_manifest_without_labels_warns(docker: Project) -> None:
    """An image without OCI labels still gets its index, unannotated."""
    result = docker.script(
        "docker-release.sh", "manifest", VERSION="1.2.3", FAKE_DOCKER_LABELS="null"
    )

    assert result.returncode == 0, result.stderr
    assert "has no org.opencontainers.image.* labels" in result.stderr
    assert _create(_calls(docker)[-1])["annotations"] == []


def test_manifest_fails_when_the_labels_cannot_be_read(docker: Project) -> None:
    """A missing arch image stops the run before anything is pushed."""
    result = docker.script(
        "docker-release.sh", "manifest", VERSION="1.2.3", FAKE_DOCKER_INSPECT_FAIL="1"
    )

    assert result.returncode == 1
    assert f"could not read the labels of {_IMAGE}:1.2.3-amd64" in result.stderr
    assert [call[2] for call in _calls(docker)] == ["inspect"]


def test_manifest_fails_when_the_push_fails(docker: Project) -> None:
    """A refused push is an error, annotated for the Actions log."""
    result = docker.script(
        "docker-release.sh",
        "manifest",
        VERSION="1.2.3",
        FAKE_DOCKER_CREATE_STATUS="1",
        GITHUB_ACTIONS="true",
    )

    assert result.returncode == 1
    assert f"::error::could not push the index {_IMAGE}:1.2.3" in result.stderr


def test_manifest_writes_the_step_summary(docker: Project, tmp_path: Path) -> None:
    """A real push says so in the job summary; a dry run does not."""
    summary = tmp_path / "summary.md"

    assert (
        docker.script(
            "docker-release.sh",
            "--dry-run",
            "manifest",
            VERSION="1.2.3",
            GITHUB_STEP_SUMMARY=str(summary),
        ).returncode
        == 0
    )
    assert not summary.exists()
    result = docker.script(
        "docker-release.sh",
        "manifest",
        VERSION="1.2.3",
        GITHUB_STEP_SUMMARY=str(summary),
    )

    assert result.returncode == 0, result.stderr
    assert summary.read_text() == f"- Pushed `{_IMAGE}:1.2.3` (final: true).\n"


# ---------------------------------------------------------------------------
# mirror
# ---------------------------------------------------------------------------


@pytest.fixture
def mirror(docker: Project) -> Project:
    """Give the project a hub.Dockerfile and set HUB_IMAGE."""
    (docker.root / "hub.Dockerfile").write_text("ARG VERSION\nFROM app:${VERSION}\n")
    docker.env["HUB_IMAGE"] = _HUB
    return docker


def _build(argv: list[str]) -> tuple[str, str]:
    """Check a mirror build's options; return its platform and metadata file."""
    assert argv[:2] == ["buildx", "build"]
    assert argv[argv.index("--file") + 1] == "hub.Dockerfile"
    assert argv[argv.index("--build-arg") + 1] == "VERSION=1.2.3"
    assert "--provenance=false" in argv
    assert "--sbom=false" in argv
    assert argv[argv.index("--output") + 1] == (
        f"type=image,name={_HUB},push-by-digest=true,name-canonical=true,push=true"
    )
    assert "--tag" not in argv
    assert argv[-1] == "."
    return argv[argv.index("--platform") + 1], argv[argv.index("--metadata-file") + 1]


def test_mirror_pushes_by_digest_then_one_index(mirror: Project) -> None:
    """Two untagged builds, then the index both tags name, from the mirror's labels."""
    result = mirror.script("docker-release.sh", "mirror", VERSION="1.2.3")

    assert result.returncode == 0, result.stderr
    amd64, arm64, inspect, create = _calls(mirror)
    assert [_build(amd64)[0], _build(arm64)[0]] == ["linux/amd64", "linux/arm64"]
    assert inspect == [
        "buildx",
        "imagetools",
        "inspect",
        f"{_HUB}@sha256:amd64",
        *_INSPECT,
    ]
    assert _create(create) == {
        "dry_run": False,
        "annotations": _ANNOTATIONS,
        "tags": [f"{_HUB}:1.2.3", f"{_HUB}:latest"],
        "sources": [f"{_HUB}@sha256:amd64", f"{_HUB}@sha256:arm64"],
    }


def test_mirror_dry_run_builds_nothing(mirror: Project) -> None:
    """A dry run prints both builds and runs no docker command at all."""
    result = mirror.script("docker-release.sh", "--dry-run", "mirror", VERSION="1.2.3")

    assert result.returncode == 0, result.stderr
    assert _calls(mirror) == []
    assert result.stdout.count("+ docker buildx build ") == 2  # noqa: PLR2004
    assert result.stdout.count("(dry run: not run)") == 2  # noqa: PLR2004
    assert "makes no index" in result.stdout


@pytest.mark.parametrize(
    ("env", "drop", "reason"),
    [
        ({"VERSION": "1.2.3a1"}, None, "only a final version is mirrored, not 1.2.3a1"),
        ({"VERSION": "1.2.3", "FINAL": "false"}, None, "only a final version"),
        ({"VERSION": "1.2.3"}, "HUB_IMAGE", "HUB_IMAGE is not set"),
        ({"VERSION": "1.2.3"}, "hub.Dockerfile", "no hub.Dockerfile"),
    ],
)
def test_mirror_refuses(
    mirror: Project, env: dict[str, str], drop: str | None, reason: str
) -> None:
    """A pre-release, no mirror image or no hub.Dockerfile stops before a build."""
    if drop == "HUB_IMAGE":
        del mirror.env["HUB_IMAGE"]
    elif drop:
        (mirror.root / drop).unlink()

    result = mirror.script("docker-release.sh", "mirror", **env)

    assert result.returncode == 1
    assert reason in result.stderr
    assert _calls(mirror) == []


# ---------------------------------------------------------------------------
# Arguments and environment
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "env", "reason"),
    [
        ((), {"VERSION": "1"}, "no subcommand given"),
        (("manifest", "mirror"), {"VERSION": "1"}, "more than one subcommand"),
        (("tag",), {"VERSION": "1"}, "unknown argument tag"),
        (("manifest",), {}, "VERSION is not set"),
        (("manifest",), {"VERSION": "1", "IMAGE": ""}, "IMAGE is not set"),
    ],
)
def test_usage_errors(
    docker: Project, args: tuple[str, ...], env: dict[str, str], reason: str
) -> None:
    """A usage mistake fails before docker runs."""
    result = docker.script("docker-release.sh", *args, **env)

    assert result.returncode == 1
    assert reason in result.stderr
    assert _calls(docker) == []


def test_help(docker: Project) -> None:
    """--help prints the usage and succeeds."""
    result = docker.script("docker-release.sh", "--help")

    assert result.returncode == 0
    assert result.stdout.startswith("Usage: bin/docker-release.sh")
