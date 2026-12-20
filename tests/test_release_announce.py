"""
bin/release-tag.sh announce, and the publish outputs that gate it in CI.

publish reports created=true only in the run that creates the GitHub Release;
the announce job runs only after that run, so a re-run never posts twice.
"""

lazy import subprocess

import pytest

from tests.release_repo import NEEDS_BASH_AND_GIT, Release, pyproject

pytestmark = NEEDS_BASH_AND_GIT

_WEBHOOK = "https://discord.invalid/api/webhooks/1/test"
_WEBHOOK_ENV = {"DISCORD_WEBHOOK_URL": _WEBHOOK}
_RELEASE_URL = "https://github.example/demo/releases/tag/v1.2.3"


# ---------------------------------------------------------------------------
# The created and final outputs that gate the announcement
# ---------------------------------------------------------------------------


def test_publish_reports_the_release_it_created(release: Release) -> None:
    """The run that creates the GitHub Release says so, for the announce job."""
    result = release.run("publish", sha=release.main)

    assert result.returncode == 0, result.stderr
    assert release.outputs() == {"created": "true", "final": "true"}


@pytest.mark.parametrize(
    ("args", "state", "extra"),
    [
        (("publish",), "draft", {}),
        (("--dry-run", "publish"), "missing", {}),
        (("publish",), "missing", {"FAKE_GH_CREATE_RACE": "1"}),
    ],
    ids=["draft", "dry-run", "another-run-created-it"],
)
def test_publish_reports_nothing_it_did_not_create(
    release: Release, args: tuple[str, ...], state: str, extra: dict[str, str]
) -> None:
    """No created output, so no announcement, unless this run created it."""
    release.set_gh_state(state)

    result = release.run(*args, sha=release.main, extra_env=extra)

    assert result.returncode == 0, result.stderr
    assert release.outputs() == {}


# ---------------------------------------------------------------------------
# announce
# ---------------------------------------------------------------------------


def _assert_webhook_hidden(
    result: subprocess.CompletedProcess[str], *posts: dict
) -> None:
    """Check that the webhook, a credential, is never printed or an argument."""
    assert "discord.invalid" not in result.stdout + result.stderr
    for post in posts:
        assert "discord.invalid" not in " ".join(post["argv"])


def test_announce_posts_the_news_section(release: Release) -> None:
    """One post: the embed links the GitHub Release and holds the NEWS section."""
    release.set_gh_state("published")

    result = release.run("announce", sha=release.main, extra_env=_WEBHOOK_ENV)

    assert result.returncode == 0, result.stderr
    (post,) = release.posts()
    assert post["config"] == f'url = "{_WEBHOOK}"\n'
    assert post["payload"] == {
        "embeds": [
            {
                "title": "demo v1.2.3 - Sub",
                "url": _RELEASE_URL,
                "description": "- New",
                "color": 0xD97700,
            }
        ],
        "allowed_mentions": {"parse": []},
    }
    assert "--fail-with-body" in post["argv"]
    assert "Announced `v1.2.3` on Discord." in (release.tmp / "summary.md").read_text()
    _assert_webhook_hidden(result, post)


def test_announce_skips_a_prerelease(release: Release) -> None:
    """An alpha has no NEWS section to announce."""
    alpha = release.commit_on("main", {"pyproject.toml": pyproject("1.2.4a0")}, "a0")

    result = release.run("announce", sha=alpha, extra_env=_WEBHOOK_ENV)

    assert result.returncode == 0, result.stderr
    assert "::notice::announce: v1.2.4a0 is a pre-release" in result.stdout
    assert not release.posts()
    assert not release.gh_calls()


@pytest.mark.parametrize("state", ["missing", "draft"])
def test_announce_needs_a_published_release(release: Release, state: str) -> None:
    """Nothing is announced that readers cannot open."""
    release.set_gh_state(state)

    result = release.run("announce", sha=release.main, extra_env=_WEBHOOK_ENV)

    assert result.returncode == 1
    assert f"::error::GitHub Release v1.2.3 is {state}, not published" in (
        result.stderr
    )
    assert not release.posts()


def test_announce_needs_the_webhook(release: Release) -> None:
    """A real run without DISCORD_WEBHOOK_URL fails before it asks GitHub."""
    release.set_gh_state("published")

    result = release.run("announce", sha=release.main)

    assert result.returncode == 1
    assert "::error::announce needs the Discord webhook" in result.stderr
    assert not release.posts()
    assert not release.gh_calls()


@pytest.mark.parametrize("extra", [{}, _WEBHOOK_ENV], ids=["no-webhook", "webhook"])
def test_announce_dry_run_prints_the_message(
    release: Release, extra: dict[str, str]
) -> None:
    """A dry run prints the message and the post, needs no webhook, posts nothing."""
    release.set_gh_state("published")

    result = release.run("--dry-run", "announce", sha=release.main, extra_env=extra)

    assert result.returncode == 0, result.stderr
    assert not release.posts()
    assert '"title": "demo v1.2.3 - Sub"' in result.stdout
    assert "+ curl --config - --fail-with-body" in result.stdout
    assert "(dry run: not run)" in result.stdout
    _assert_webhook_hidden(result)


def test_announce_refused(release: Release) -> None:
    """A refused post fails the step with Discord's answer, not the webhook."""
    release.set_gh_state("published")
    env = {**_WEBHOOK_ENV, "FAKE_CURL_FAIL": "1"}

    result = release.run("announce", sha=release.main, extra_env=env)

    assert result.returncode == 1
    assert "::error::Discord did not accept the announcement of v1.2.3" in (
        result.stderr
    )
    assert "Unknown Webhook" in result.stdout
    _assert_webhook_hidden(result, *release.posts())


def test_all_never_announces(release: Release) -> None:
    """A local all releases without posting, even with a webhook set."""
    result = release.run(sha=release.main, extra_env=_WEBHOOK_ENV)

    assert result.returncode == 0, result.stderr
    assert release.creates()
    assert not release.posts()
