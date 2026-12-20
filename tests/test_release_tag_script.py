"""
copy/python/bin/release-tag.sh against a throwaway origin.

tests/release_repo.py builds the origin and the fake gh and curl; the release
fixture in conftest.py hands each test a fresh one. Announcing is in
test_release_announce.py.
"""

import shutil
import subprocess
lazy from pathlib import Path

import pytest

from tests.release_repo import (
    BASH,
    GIT,
    NEEDS_BASH_AND_GIT,
    ROOT,
    SCRIPT,
    Release,
    commit,
    git,
    pyproject,
)

pytestmark = NEEDS_BASH_AND_GIT

_TAG = "v1.2.3"


# ---------------------------------------------------------------------------
# 1-3: the happy path, a re-run and a clash
# ---------------------------------------------------------------------------


def _assert_create(create: dict, title: str, flags: list[str], notes: str) -> None:
    argv = create["argv"]
    assert argv[:4] == ["release", "create", argv[2], "--verify-tag"]
    assert argv[argv.index("--title") + 1] == title
    assert argv[-len(flags) :] == flags
    assert create["notes"] == notes


def test_fresh_run(release: Release) -> None:
    """Tag, release and an -s ours merge that keeps develop's tree."""
    result = release.run(sha=release.main)
    assert result.returncode == 0, result.stderr

    assert release.remote_ref(f"refs/tags/{_TAG}") == release.main
    assert git(release.origin, "cat-file", "-t", _TAG) == "commit"
    (create,) = release.creates()
    assert create["argv"][2] == _TAG
    _assert_create(create, "v1.2.3 - Sub", ["--latest"], "- New\n")
    merge = release.develop_merge(release.develop, release.main)
    assert release.tree(merge) == release.tree(release.develop)
    assert "Merged" in (release.tmp / "summary.md").read_text()


def test_rerun_is_a_noop(release: Release) -> None:
    """A second full run skips every step."""
    assert release.run(sha=release.main).returncode == 0
    refs = release.remote_refs()

    result = release.run(sha=release.main)

    assert result.returncode == 0, result.stderr
    assert release.remote_refs() == refs
    assert len(release.creates()) == 1
    assert release.outputs() == {}
    assert "tag: v1.2.3 already at" in result.stdout
    assert "already exists" in result.stdout
    assert "develop already contains" in result.stdout


def test_tag_at_another_sha(release: Release) -> None:
    """A version already tagged elsewhere fails before anything is written."""
    release.push_tag(_TAG, release.base)
    refs = release.remote_refs()

    result = release.run(sha=release.main)

    assert result.returncode == 1
    assert f"::error::{_TAG} already released at {release.base[:7]}" in result.stderr
    assert release.remote_refs() == refs
    assert not release.creates()


# ---------------------------------------------------------------------------
# 4-5, 11-12: merge-back paths
# ---------------------------------------------------------------------------


def test_normal_path_merge(release: Release) -> None:
    """A main-only commit (an admin fix push) gets a real merge."""
    fix = release.commit_on("main", {"hotfix.txt": "fix\n"}, "fix version")

    result = release.run(sha=fix)

    assert result.returncode == 0, result.stderr
    assert "merging normally" in result.stdout
    merge = release.develop_merge(release.develop, fix)
    assert release.show(merge, "hotfix.txt") == "fix"
    assert release.show(merge, "app.txt") == "two"


def test_conflict_leaves_develop_alone(release: Release) -> None:
    """A real conflict fails loudly, names the file and pushes nothing."""
    moved = release.commit_on("develop", {"app.txt": "three\n"}, "develop moves on")
    fix = release.commit_on("main", {"app.txt": "hotfix\n"}, "hotfix on main")

    result = release.run(sha=fix)

    assert result.returncode == 1
    assert "conflicts in: app.txt" in result.stderr
    assert release.remote_ref("refs/heads/develop") == moved


def test_fast_path_keeps_a_later_develop_revert(release: Release) -> None:
    """-s ours keeps develop's tree, including a revert made after the PR."""
    revert = release.commit_on("develop", {"app.txt": "one\n"}, "Revert app change")

    result = release.run(sha=release.main)

    assert result.returncode == 0, result.stderr
    merge = release.develop_merge(revert, release.main)
    assert release.tree(merge) == release.tree(revert)
    assert release.show(merge, "app.txt") == "one"


def test_normal_path_workflow_warning(release: Release) -> None:
    """A merge that changes develop's workflows warns before the push."""
    wf = ".github/workflows/x.yml"
    fix = release.commit_on("main", {wf: "name: x\n"}, "workflow hotfix")

    result = release.run(sha=fix)

    assert result.returncode == 0, result.stderr
    assert f"::warning::the merge changes develop's workflow files ({wf})" in (
        result.stderr
    )


# Pushes a racing commit to develop just before the script's first develop push.
_RACING_GIT = """#!/usr/bin/env bash
if [[ "$*" == *HEAD:refs/heads/develop* && ! -e "$RACE_DONE" ]]; then
  touch "$RACE_DONE"
  "$REAL_GIT" -C "$RACE_SEED" push -q origin "$RACE_SHA:refs/heads/develop"
fi
exec "$REAL_GIT" "$@"
"""


def test_develop_moving_during_the_push_is_retried(release: Release) -> None:
    """A develop push rejected because develop moved is merged and pushed again."""
    git(release.seed, "switch", "-q", "develop")
    racer = commit(release.seed, "Racing develop commit", {"race.txt": "race\n"})
    wrapper = release.tmp / "fakebin" / "git"
    wrapper.write_text(_RACING_GIT)
    wrapper.chmod(0o755)
    race_env = {
        "REAL_GIT": GIT,
        "RACE_DONE": str(release.tmp / "race-done"),
        "RACE_SEED": str(release.seed),
        "RACE_SHA": racer,
    }

    result = release.run(sha=release.main, extra_env=race_env)

    assert result.returncode == 0, result.stderr
    assert "retrying (1/3)" in result.stdout
    release.develop_merge(racer, release.main)


# ---------------------------------------------------------------------------
# 6-8: GitHub Release flags
# ---------------------------------------------------------------------------


def test_alpha_is_a_prerelease(release: Release) -> None:
    """An alpha needs no NEWS section and is never latest."""
    alpha = release.commit_on("main", {"pyproject.toml": pyproject("1.2.4a0")}, "a0")

    assert release.run("tag", sha=alpha).returncode == 0
    result = release.run("publish", sha=alpha)

    assert result.returncode == 0, result.stderr
    assert release.remote_ref("refs/tags/v1.2.4a0") == alpha
    (create,) = release.creates()
    flags = ["--prerelease", "--latest=false"]
    _assert_create(create, "v1.2.4a0", flags, "Pre-release v1.2.4a0\n")
    assert release.outputs() == {"created": "true", "final": "false"}


# Holds back the tag listing until release_info.py has had time to exit.
_SLOW_LS_REMOTE_GIT = """#!/usr/bin/env bash
if [[ "$1" == ls-remote && "$*" == *--refs* ]]; then
  sleep 0.5
fi
exec "$REAL_GIT" "$@"
"""


def test_tag_listing_outlived_by_its_reader(release: Release) -> None:
    """is-latest exiting before git ls-remote writes does not fail publish."""
    alpha = release.commit_on("main", {"pyproject.toml": pyproject("1.2.4a0")}, "a0")
    release.push_tag("v1.2.4a0", alpha)
    wrapper = release.tmp / "fakebin" / "git"
    wrapper.write_text(_SLOW_LS_REMOTE_GIT)
    wrapper.chmod(0o755)

    result = release.run("publish", sha=alpha, extra_env={"REAL_GIT": GIT})

    assert result.returncode == 0, result.stderr
    (create,) = release.creates()
    assert create["argv"][-2:] == ["--prerelease", "--latest=false"]


def test_older_hotfix_is_not_latest(release: Release) -> None:
    """A final release older than the newest final tag is not latest."""
    release.push_tag("v2.0.0", release.base)

    result = release.run("publish", sha=release.main)

    assert result.returncode == 0, result.stderr
    (create,) = release.creates()
    assert create["argv"][-1] == "--latest=false"
    assert "--prerelease" not in create["argv"]


def test_existing_draft_is_left_alone(release: Release) -> None:
    """A draft someone made by hand wins; the job warns and moves on."""
    release.set_gh_state("draft")

    result = release.run(sha=release.main)

    assert result.returncode == 0, result.stderr
    assert not release.creates()
    assert "::warning::publish: GitHub Release v1.2.3 exists as a draft" in (
        result.stderr
    )


# ---------------------------------------------------------------------------
# 9-10: dry run and a local run
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("args", "extra"),
    [(("--dry-run",), {}), ((), {"RELEASE_DRY_RUN": "1"})],
    ids=["flag", "env"],
)
def test_dry_run_writes_nothing(
    release: Release, args: tuple[str, ...], extra: dict[str, str]
) -> None:
    """--dry-run prints every remote write and performs none."""
    refs = release.remote_refs()

    result = release.run(*args, sha=release.main, extra_env=extra)

    assert result.returncode == 0, result.stderr
    assert release.remote_refs() == refs
    assert not release.creates()
    assert f"+ git push origin {release.main}:refs/tags/{_TAG}" in result.stdout
    assert "+ gh release create v1.2.3 --verify-tag" in result.stdout
    assert "+ git -C" in result.stdout
    assert "HEAD:refs/heads/develop" in result.stdout


def _checkout_state(repo: Path) -> tuple[str, ...]:
    return (
        git(repo, "rev-parse", "HEAD"),
        git(repo, "branch", "--show-current"),
        git(repo, "status", "--porcelain"),
        git(repo, "tag", "--list"),
        git(repo, "stash", "list"),
    )


def test_local_run_leaves_the_checkout_alone(release: Release) -> None:
    """Without RELEASE_SHA it releases origin/main without touching the clone."""
    git(release.clone, "switch", "-q", "-c", "feature", "origin/develop")
    commit(release.clone, "local work", {"local.txt": "mine\n"})
    (release.clone / "app.txt").write_text("uncommitted\n")
    (release.clone / "untracked.txt").write_text("untracked\n")
    before = _checkout_state(release.clone)

    result = release.run(sha=None, actions=False)

    assert result.returncode == 0, result.stderr
    assert _checkout_state(release.clone) == before
    assert release.remote_ref(f"refs/tags/{_TAG}") == release.main
    release.develop_merge(release.develop, release.main)


# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------


def test_preflight_missing_news_section(release: Release) -> None:
    """A final version without its NEWS section fails the preflight."""
    bump = release.commit_on("main", {"pyproject.toml": pyproject("1.2.4")}, "bump")
    refs = release.remote_refs()

    result = release.run("preflight", sha=bump)

    assert result.returncode != 0
    assert "::error::NEWS.md needs a non-empty '## v1.2.4' section" in result.stderr
    assert release.remote_refs() == refs


@pytest.mark.parametrize(("version", "code"), [("v1.2.3", 0), ("1.2.4", 2)])
def test_preflight_version_assertion(release: Release, version: str, code: int) -> None:
    """A positional VERSION only asserts what pyproject.toml says."""
    result = release.run("preflight", version, sha=release.main)

    assert result.returncode == code, result.stderr
    assert not release.gh_calls()


# ---------------------------------------------------------------------------
# 13: static checks, the only shell lint CI runs
# ---------------------------------------------------------------------------


def test_script_parses() -> None:
    """Check that bash -n accepts the script."""
    subprocess.run([BASH, "-n", str(SCRIPT)], check=True)  # noqa: S603


@pytest.mark.skipif(not shutil.which("shellcheck"), reason="needs shellcheck")
def test_script_passes_shellcheck() -> None:
    """Shellcheck is clean."""
    shellcheck = shutil.which("shellcheck") or ""
    subprocess.run(  # noqa: S603
        [shellcheck, "--external-sources", str(SCRIPT)],
        check=True,
        cwd=ROOT,
    )
