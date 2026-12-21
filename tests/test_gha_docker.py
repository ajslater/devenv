"""
The Docker workflows in copy/ci/.github: the ghcr.io release and the mirror.

devenv-docker.yml builds each arch natively and joins them in a manifest;
devenv-docker-hub.yml mirrors a final release only while the Docker Hub
password is set, and no step but the login sees it. When they run is the
caller's business, in test_gha_callers.py.
"""

import json
from typing import Any
lazy from pathlib import Path

from tests.gha import CI, WORKFLOWS, load, trigger

_DOCKER = load(WORKFLOWS / "devenv-docker.yml")
_DOCKER_HUB = load(WORKFLOWS / "devenv-docker-hub.yml")


# ---------------------------------------------------------------------------
# devenv-docker.yml: the ghcr.io release
# ---------------------------------------------------------------------------


def _steps_of(workflow: dict[str, Any], job_id: str) -> dict[str, dict[str, Any]]:
    return {step["name"]: step for step in workflow["jobs"][job_id]["steps"]}


def test_docker_takes_the_version_and_no_secrets() -> None:
    """The ghcr.io push uses the job's own token, so nothing is passed in."""
    call = trigger(_DOCKER)["workflow_call"]
    assert set(call) == {"inputs"}
    assert set(call["inputs"]) == {"version", "final"}
    assert call["inputs"]["version"]["required"] is True
    assert call["inputs"]["final"]["type"] == "boolean"
    assert _DOCKER["env"]["IMAGE"] == "ghcr.io/${{ github.repository }}"
    assert "secrets." not in json.dumps(_DOCKER)


def test_docker_builds_each_arch_natively_before_the_manifest() -> None:
    """amd64 and arm64 each on their own runner, then one manifest job."""
    jobs = _DOCKER["jobs"]
    assert set(jobs) == {"build", "manifest"}
    assert jobs["manifest"]["needs"] == "build"
    build = jobs["build"]
    assert build["strategy"]["matrix"]["include"] == [
        {"arch": "amd64", "runner": "ubuntu-latest"},
        {"arch": "arm64", "runner": "ubuntu-24.04-arm"},
    ]
    assert build["runs-on"] == "${{ matrix.runner }}"
    for job in jobs.values():
        assert job["permissions"] == {"contents": "read", "packages": "write"}


def test_docker_build_args_and_tag() -> None:
    """The last stage, VERSION and WHEEL, tagged <version>-<arch>, gha cache."""
    steps = _steps_of(_DOCKER, "build")
    options = steps["Build and push"]["with"]
    assert "target" not in options
    assert options["build-args"].splitlines() == [
        "VERSION=${{ inputs.version }}",
        "WHEEL=${{ steps.wheel.outputs.wheel }}",
    ]
    assert options["platforms"] == "linux/${{ matrix.arch }}"
    assert (
        options["tags"] == "${{ env.IMAGE }}:${{ inputs.version }}-${{ matrix.arch }}"
    )
    assert options["push"] is True
    assert options["cache-to"] == "type=gha,scope=build-${{ matrix.arch }},mode=max"
    names = list(steps)
    assert names.index("Download dist artifact") < names.index("Wheel")
    assert steps["Download dist artifact"]["with"] == {
        "name": "python-dist",
        "path": "dist/",
    }
    assert steps["Wheel"]["id"] == "wheel"


def test_docker_manifest_runs_the_script() -> None:
    """bin/docker-release.sh manifest, given the version and finality."""
    step = _steps_of(_DOCKER, "manifest")["Create and push the manifest"]
    assert step["run"] == "bin/docker-release.sh manifest"
    assert step["env"] == {
        "VERSION": "${{ inputs.version }}",
        "FINAL": "${{ inputs.final }}",
    }


# ---------------------------------------------------------------------------
# devenv-docker-hub.yml: the deprecated Docker Hub mirror
# ---------------------------------------------------------------------------

_HUB_SECRETS = ("secrets.dockerhub-username", "secrets.dockerhub-password")


def _hub_steps() -> dict[str, dict[str, Any]]:
    return _steps_of(_DOCKER_HUB, "mirror")


def test_docker_hub_takes_optional_credentials() -> None:
    """A repository without them still calls the workflow, which then skips."""
    call = trigger(_DOCKER_HUB)["workflow_call"]
    assert set(call["inputs"]) == {"version"}
    assert set(call["secrets"]) == {"dockerhub-username", "dockerhub-password"}
    for secret in call["secrets"].values():
        assert secret["required"] is False
    assert _DOCKER_HUB["env"]["HUB_IMAGE"] == "docker.io/${{ github.repository }}"


def test_docker_hub_steps_switch_on_the_password() -> None:
    """The job env only says whether there is a password, and every step tests it."""
    (job,) = _DOCKER_HUB["jobs"].values()
    assert job["env"] == {
        "DOCKERHUB_ENABLED": "${{ secrets.dockerhub-password != '' }}"
    }
    assert {step["if"] for step in job["steps"]} == {"env.DOCKERHUB_ENABLED == 'true'"}
    assert job["permissions"] == {"contents": "read", "packages": "read"}


def test_only_the_docker_hub_login_sees_the_credentials() -> None:
    """No other step, and no run: script, holds the Docker Hub secrets."""
    holders = [
        name
        for name, step in _hub_steps().items()
        if any(secret in json.dumps(step) for secret in _HUB_SECRETS)
    ]
    assert holders == ["Log in to Docker Hub"]
    login = _hub_steps()["Log in to Docker Hub"]
    assert login["uses"].startswith("docker/login-action@")
    assert login["with"] == {
        "username": "${{ secrets.dockerhub-username }}",
        "password": "${{ secrets.dockerhub-password }}",
    }


def test_docker_hub_mirror_runs_the_script() -> None:
    """bin/docker-release.sh mirror, given only the version."""
    mirror = _hub_steps()["Build and push the mirror"]
    assert mirror["run"] == "bin/docker-release.sh mirror"
    assert mirror["env"] == {"VERSION": "${{ inputs.version }}"}


def test_docker_workflows_run_scripts_the_ci_feature_ships() -> None:
    """Each run: line names a bin/ script in copy/ci."""
    for workflow in (_DOCKER, _DOCKER_HUB):
        for job in workflow["jobs"].values():
            for step in job["steps"]:
                script = step.get("run", "").split(" ")[0]
                if script.startswith("bin/"):
                    assert (CI / Path(script)).is_file(), script
