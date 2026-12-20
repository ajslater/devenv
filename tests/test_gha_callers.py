"""
The standard copy/gha_std ci.yml, the one caller of the devenv blocks.

Every ci project runs it, so it holds every job: the check, both Docker jobs,
PyPI and the release. These are its rules: when each job may run, the
secrets it passes by name, and what PyPI trusted publishing needs.
"""

from typing import Any

from tests.gha import ACTIONS, STD_CALLER, WORKFLOWS, load, trigger

_CALL_CHECK = "./.github/workflows/devenv-check.yml"
_CALL_RELEASE = "./.github/workflows/devenv-release.yml"
_CALL_DOCKER = "./.github/workflows/devenv-docker.yml"
_CALL_DOCKER_HUB = "./.github/workflows/devenv-docker-hub.yml"
_PYPI = "./.github/actions/devenv-pypi"
# A skipped Docker job counts as done only when the project switched it off.
_DOCKER_DONE = (
    "(needs.docker.result == 'success'"
    " || (needs.docker.result == 'skipped' && needs.ci.outputs.docker != 'true'))"
)
_DOCKER_HUB_DONE = (
    "(needs.docker-hub.result == 'success'"
    " || (needs.docker-hub.result == 'skipped'"
    " && (needs.ci.outputs.docker != 'true' || needs.ci.outputs.final != 'true')))"
)


# ---------------------------------------------------------------------------
# The jobs and when they run
# ---------------------------------------------------------------------------


def _caller_jobs() -> dict[str, dict[str, Any]]:
    return load(STD_CALLER)["jobs"]


def _if(job_id: str) -> str:
    """Return a job's condition with the folded >- line breaks as spaces."""
    return " ".join(_caller_jobs()[job_id]["if"].split())


def _needs(job: dict[str, Any]) -> list[str]:
    needs = job.get("needs", [])
    return [needs] if isinstance(needs, str) else needs


def _downstream(jobs: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Return every job that runs after the check."""
    return {
        job_id: job for job_id, job in jobs.items() if job.get("uses") != _CALL_CHECK
    }


def _ancestors(jobs: dict[str, dict[str, Any]], job_id: str) -> set[str]:
    found: set[str] = set()
    todo = _needs(jobs[job_id])
    while todo:
        need = todo.pop()
        if need not in found:
            found.add(need)
            todo.extend(_needs(jobs[need]))
    return found


def test_std_caller_is_managed() -> None:
    """
    The standard caller runs on main pushes and PRs into main or develop.

    Only a pull request's run is cancelled by a newer push: cancelling a main
    run could cut between the PyPI publish and the tag.
    """
    text = STD_CALLER.read_text()
    assert text.startswith("# Managed by devenv (copy/gha_std).")
    workflow = load(STD_CALLER)
    assert trigger(workflow) == {
        "push": {"branches": ["main"]},
        "pull_request": {"branches": ["main", "develop"]},
    }
    assert workflow["concurrency"]["cancel-in-progress"] == (
        "${{ github.event_name == 'pull_request' }}"
    )


def test_caller_jobs() -> None:
    """The check, the two Docker jobs, PyPI and the release, each by its block."""
    jobs = _caller_jobs()
    assert {job_id: job.get("uses") for job_id, job in jobs.items()} == {
        "ci": _CALL_CHECK,
        "docker": _CALL_DOCKER,
        "docker-hub": _CALL_DOCKER_HUB,
        "pypi": None,
        "release": _CALL_RELEASE,
    }
    assert [jobs[job_id]["name"] for job_id in jobs] == [
        "CI",
        "Docker",
        "Docker Hub",
        "Publish to PyPI",
        "Release",
    ]


def test_caller_runs_the_check_once_as_ci() -> None:
    """One ci job calls devenv-check with the permissions its jobs need."""
    jobs = _caller_jobs()
    checks = [job_id for job_id, job in jobs.items() if job.get("uses") == _CALL_CHECK]
    assert checks == ["ci"]
    assert jobs["ci"]["name"] == "CI"
    assert jobs["ci"]["permissions"] == {
        "contents": "read",
        "actions": "read",
        "packages": "write",
        "checks": "write",
    }


def test_caller_downstream_jobs_need_explicit_success() -> None:
    """
    Every later job checks !cancelled() and an explicit result.

    The implicit success() skips a job after any skipped ancestor, and
    !failure() ignores cancelled ones.
    """
    for job_id, job in _downstream(_caller_jobs()).items():
        condition = _if(job_id)
        assert "!cancelled()" in condition, job_id
        for need in [need for need in _needs(job) if need != "ci"] or ["ci"]:
            assert f"needs.{need}.result ==" in condition, (job_id, need)


def test_caller_triggers_come_from_ci() -> None:
    """Later jobs read the gate's outputs and never test the event themselves."""
    for job_id, job in _downstream(_caller_jobs()).items():
        assert "ci" in _needs(job), job_id
        for event_test in ("github.event_name", "github.ref", "base_ref", "head_ref"):
            assert event_test not in job["if"], (job_id, event_test)
        if _needs(job) == ["ci"]:
            assert "needs.ci.outputs.deploy == 'true'" in job["if"], job_id


def test_caller_release_runs_last() -> None:
    """The release waits for every deploy job and only runs on outputs.release."""
    jobs = _caller_jobs()
    releases = [
        job_id for job_id, job in jobs.items() if job.get("uses") == _CALL_RELEASE
    ]
    assert len(releases) == 1
    (release_id,) = releases
    release = jobs[release_id]
    assert "needs.ci.outputs.release == 'true'" in release["if"]
    assert release["permissions"] == {"contents": "write"}
    deploy_jobs = set(_downstream(jobs)) - {release_id}
    assert deploy_jobs <= _ancestors(jobs, release_id)


def test_caller_release_passes_only_the_webhook() -> None:
    """
    The release gets the Discord webhook by name, never secrets: inherit.

    One Actions secret, DISCORD_RELEASES_WEBHOOK, serves every project.
    """
    (release,) = [
        job for job in _caller_jobs().values() if job.get("uses") == _CALL_RELEASE
    ]
    declared = trigger(load(WORKFLOWS / "devenv-release.yml"))["workflow_call"]
    assert set(release["secrets"]) == set(declared["secrets"])
    assert release["secrets"] == {
        "discord-webhook": "${{ secrets.DISCORD_RELEASES_WEBHOOK }}"
    }


def test_docker_runs_only_when_switched_on() -> None:
    """The ghcr.io release runs on a deploy run whose project set docker-release."""
    condition = _if("docker")
    assert "needs.ci.result == 'success'" in condition
    assert "needs.ci.outputs.deploy == 'true'" in condition
    assert "needs.ci.outputs.docker == 'true'" in condition
    docker = _caller_jobs()["docker"]
    assert docker["needs"] == "ci"
    assert docker["with"] == {
        "version": "${{ needs.ci.outputs.version }}",
        "final": "${{ needs.ci.outputs.final == 'true' }}",
    }
    assert docker["permissions"] == {"contents": "read", "packages": "write"}
    assert "secrets" not in docker


def test_docker_hub_follows_docker_for_a_final_version() -> None:
    """The mirror needs the ghcr.io image it is FROM, and mirrors finals only."""
    hub = _caller_jobs()["docker-hub"]
    assert hub["needs"] == ["ci", "docker"]
    condition = _if("docker-hub")
    assert "needs.docker.result == 'success'" in condition
    assert "needs.ci.outputs.final == 'true'" in condition
    assert hub["with"] == {"version": "${{ needs.ci.outputs.version }}"}
    assert hub["permissions"] == {"contents": "read", "packages": "read"}


def test_docker_hub_secrets_go_by_name() -> None:
    """The Docker Hub login, by name and never secrets: inherit, as declared."""
    hub = _caller_jobs()["docker-hub"]
    declared = trigger(load(WORKFLOWS / "devenv-docker-hub.yml"))["workflow_call"]
    assert set(hub["secrets"]) == set(declared["secrets"])
    assert hub["secrets"] == {
        "dockerhub-username": "${{ secrets.DOCKER_USER }}",
        "dockerhub-password": "${{ secrets.DOCKER_PASS }}",
    }


def test_pypi_waits_for_docker_and_not_for_docker_hub() -> None:
    """Images before PyPI; the mirror runs beside it and holds back only the release."""
    pypi = _caller_jobs()["pypi"]
    assert pypi["needs"] == ["ci", "docker"]
    condition = _if("pypi")
    assert _DOCKER_DONE in condition
    assert "docker-hub" not in condition


def test_release_waits_for_both_docker_jobs() -> None:
    """A skipped Docker job counts only when switched off, never when it failed."""
    release = _caller_jobs()["release"]
    assert release["needs"] == ["ci", "docker", "docker-hub", "pypi"]
    condition = _if("release")
    assert "needs.pypi.result == 'success'" in condition
    assert _DOCKER_DONE in condition
    assert _DOCKER_HUB_DONE in condition


# ---------------------------------------------------------------------------
# devenv-pypi: a token while one is passed, trusted publishing without
# ---------------------------------------------------------------------------


def _pypi_jobs(jobs: dict[str, dict[str, Any]]) -> list[str]:
    return [
        job_id
        for job_id, job in jobs.items()
        if any(step.get("uses") == _PYPI for step in job.get("steps", []))
    ]


def _pypi_publishes(action: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the action's uv publish steps keyed by their condition."""
    return {
        step["if"]: step
        for step in action["runs"]["steps"]
        if step.get("run", "").startswith("uv publish ")
    }


def test_pypi_publishes_with_a_token_or_trusted_publishing() -> None:
    """
    A passed token publishes as before; an empty one means trusted publishing.

    A caller's secrets.PYPI_TOKEN is empty once the secret is deleted, so each
    repo switches when its secret goes. UV_PUBLISH_TOKEN must then stay unset.
    """
    action = load(ACTIONS / "devenv-pypi" / "action.yml")
    token = action["inputs"]["token"]
    assert token["required"] is False
    assert token["default"] == ""
    publishes = _pypi_publishes(action)
    assert set(publishes) == {"inputs.token != ''", "inputs.token == ''"}
    with_token = publishes["inputs.token != ''"]
    assert with_token["env"] == {"UV_PUBLISH_TOKEN": "${{ inputs.token }}"}
    trusted = publishes["inputs.token == ''"]
    assert "env" not in trusted
    assert "--trusted-publishing always" in trusted["run"]
    for step in publishes.values():
        assert step["run"].endswith(" --check-url https://pypi.org/simple/ dist/*")


def test_caller_pypi_job_can_get_an_identity_token() -> None:
    """Trusted publishing fails at the token exchange without id-token: write."""
    jobs = _caller_jobs()
    publishers = _pypi_jobs(jobs)
    assert publishers
    for job_id in publishers:
        assert jobs[job_id]["permissions"]["id-token"] == "write", job_id


def test_only_ci_yml_publishes_to_pypi() -> None:
    """
    The publish runs in ci.yml itself, never in a reusable workflow.

    Each PyPI publisher names ci.yml, and PyPI refuses trusted publishing from
    inside a reusable workflow.
    """
    assert STD_CALLER.name == "ci.yml"
    for path in WORKFLOWS.glob("devenv-*.yml"):
        assert not _pypi_jobs(load(path)["jobs"]), path
