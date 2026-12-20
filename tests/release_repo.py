"""
A throwaway origin for the tests of copy/python/bin/release-tag.sh.

A bare origin whose main holds a squash-style release commit with the same
tree as a commit on develop, the way a develop -> main PR lands. A fake ``gh``
on PATH logs every call and answers ``gh release view`` from a state file, so
nothing reaches GitHub, and a fake ``curl`` logs every post, so nothing
reaches Discord.
"""

import json
import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "copy" / "python" / "bin" / "release-tag.sh"
# RELEASE_TAG_TEST_BASH=/bin/bash runs the suite under macOS's bash 3.2.
BASH = os.environ.get("RELEASE_TAG_TEST_BASH") or shutil.which("bash") or ""
GIT = shutil.which("git") or ""

NEEDS_BASH_AND_GIT = pytest.mark.skipif(not (BASH and GIT), reason="needs bash and git")

_MERGE_MSG = "Merge branch 'main' into develop"
_NEWS_122 = "## v1.2.2\n\n- Old\n"
_NEWS_123 = "## v1.2.3 - Sub\n\n- New\n"
_STRIPPED_ENV_PREFIXES = ("DISCORD_", "GH_", "GIT_", "GITHUB_", "RELEASE_")
# A startup file named by these could reset PATH and hide the fake gh.
_STRIPPED_ENV_KEYS = frozenset(("BASH_ENV", "CDPATH", "ENV"))
_GIT_ENV = {
    "GIT_AUTHOR_NAME": "Release Test",
    "GIT_AUTHOR_EMAIL": "release@example.com",
    "GIT_COMMITTER_NAME": "Release Test",
    "GIT_COMMITTER_EMAIL": "release@example.com",
    # Keep the developer's own git config (signing, hooks, aliases) out.
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
}

_FAKE_GH = """#!{python}
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
entry = {{"argv": args}}
state_file = Path(os.environ["FAKE_GH_STATE"])
state = state_file.read_text().strip() if state_file.exists() else "missing"
if args[:2] == ["release", "view"]:
    if state == "missing":
        sys.stderr.write("release not found\\n")
        code = 1
    elif args[args.index("--json") + 1] == "url":
        print("https://github.example/demo/releases/tag/" + args[2])
        code = 0
    else:
        print("true" if state == "draft" else "false")
        code = 0
elif args[:2] == ["release", "create"]:
    entry["notes"] = Path(args[args.index("--notes-file") + 1]).read_text()
    state_file.write_text("published")
    # Another run created it first: this create fails, the release exists.
    code = 1 if os.environ.get("FAKE_GH_CREATE_RACE") else 0
else:
    code = 2
with Path(os.environ["FAKE_GH_LOG"]).open("a") as log:
    log.write(json.dumps(entry) + "\\n")
sys.exit(code)
"""

# Logs the webhook config read from stdin and the payload file it would post.
_FAKE_CURL = """#!{python}
import json, os, sys
from pathlib import Path

args = sys.argv[1:]
entry = {{"argv": args}}
if args[args.index("--config") + 1] == "-":
    entry["config"] = sys.stdin.read()
data = args[args.index("--data-binary") + 1]
entry["payload"] = json.loads(Path(data.removeprefix("@")).read_text())
with Path(os.environ["FAKE_CURL_LOG"]).open("a") as log:
    log.write(json.dumps(entry) + "\\n")
if os.environ.get("FAKE_CURL_FAIL"):
    print('{{"message": "Unknown Webhook", "code": 10015}}')
    sys.stderr.write("curl: (22) The requested URL returned error: 404\\n")
    sys.exit(22)
"""


def _base_env() -> dict[str, str]:
    env = {
        key: value
        for key, value in os.environ.items()
        if not key.startswith(_STRIPPED_ENV_PREFIXES) and key not in _STRIPPED_ENV_KEYS
    }
    env.update(_GIT_ENV)
    return env


def git(cwd: Path, *args: str) -> str:
    """Run git in cwd without the developer's config; return its stdout."""
    result = subprocess.run(  # noqa: S603
        [GIT, *args],
        cwd=cwd,
        env=_base_env(),
        check=True,
        capture_output=True,
        text=True,
    )
    return result.stdout.strip()


def pyproject(version: str) -> str:
    """Return a pyproject.toml for the demo project at this version."""
    return f'[project]\nname = "demo"\nversion = "{version}"\n'


def _news(*sections: str) -> str:
    return "# News\n\n" + "\n".join(sections)


def commit(repo: Path, message: str, files: dict[str, str]) -> str:
    """Write the files, commit them all and return the commit."""
    for name, text in files.items():
        path = repo / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


@dataclass
class Release:
    """A bare origin, a seed repo that writes to it, and a caller's clone."""

    tmp: Path
    origin: Path
    seed: Path
    clone: Path
    base: str
    develop: str
    main: str

    # -- building scenarios -------------------------------------------------

    def commit_on(self, branch: str, files: dict[str, str], message: str) -> str:
        """Commit on a branch in the seed repo and push it to origin."""
        git(self.seed, "switch", "-q", branch)
        sha = commit(self.seed, message, files)
        git(self.seed, "push", "-q", "origin", branch)
        return sha

    def push_tag(self, tag: str, sha: str) -> None:
        """Put a lightweight tag straight into origin."""
        git(self.origin, "update-ref", f"refs/tags/{tag}", sha)

    def set_gh_state(self, state: str) -> None:
        """Set what the fake gh reports for release view."""
        (self.tmp / "gh-state").write_text(state)

    # -- running ------------------------------------------------------------

    def run(
        self,
        *args: str,
        sha: str | None,
        actions: bool = True,
        extra_env: dict[str, str] | None = None,
    ) -> subprocess.CompletedProcess[str]:
        """Run the script from the clone; sha=None is a local run."""
        # A CI checkout has every commit; fetch what the scenario pushed.
        git(self.clone, "fetch", "-q", "--no-tags", "origin")
        # Each run is its own step: outputs() reads this run's alone.
        self._output.unlink(missing_ok=True)
        env = _base_env()
        env.update(
            PATH=f"{self.tmp / 'fakebin'}{os.pathsep}{env.get('PATH', '')}",
            TMPDIR=str(self.tmp / "script-tmp"),
            GITHUB_STEP_SUMMARY=str(self.tmp / "summary.md"),
            GITHUB_OUTPUT=str(self._output),
            FAKE_GH_LOG=str(self.tmp / "gh-log.jsonl"),
            FAKE_GH_STATE=str(self.tmp / "gh-state"),
            FAKE_CURL_LOG=str(self.tmp / "curl-log.jsonl"),
        )
        env.update(extra_env or {})
        if actions:
            env["GITHUB_ACTIONS"] = "true"
        if sha:
            env["RELEASE_SHA"] = sha
        result = subprocess.run(  # noqa: S603
            [BASH, str(SCRIPT), *args],
            cwd=self.clone,
            env=env,
            check=False,
            capture_output=True,
            text=True,
        )
        self._assert_cleaned_up()
        return result

    def _assert_cleaned_up(self) -> None:
        leftovers = list((self.tmp / "script-tmp").iterdir())
        assert not leftovers, f"temp files left behind: {leftovers}"
        worktrees = git(self.clone, "worktree", "list", "--porcelain")
        assert worktrees.count("worktree ") == 1, worktrees

    # -- inspecting ---------------------------------------------------------

    @property
    def _output(self) -> Path:
        return self.tmp / "github-output"

    def outputs(self) -> dict[str, str]:
        """Return the step outputs the last run set."""
        if not self._output.exists():
            return {}
        lines = self._output.read_text().splitlines()
        return dict(line.split("=", 1) for line in lines)

    def posts(self) -> list[dict]:
        """Return every fake curl call, oldest first."""
        log = self.tmp / "curl-log.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def remote_ref(self, ref: str) -> str:
        """Return the sha of a ref in origin, or '' when absent."""
        return git(self.origin, "for-each-ref", "--format=%(objectname)", ref)

    def remote_refs(self) -> str:
        """Return every ref in origin, for before/after comparisons."""
        return git(self.origin, "for-each-ref")

    def gh_calls(self) -> list[dict]:
        """Return every fake gh call, oldest first."""
        log = self.tmp / "gh-log.jsonl"
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def creates(self) -> list[dict]:
        """Return only the gh release create calls."""
        return [
            call
            for call in self.gh_calls()
            if call["argv"][:2] == ["release", "create"]
        ]

    def tree(self, rev: str) -> str:
        """Return the tree of a commit in origin."""
        return git(self.origin, "rev-parse", f"{rev}^{{tree}}")

    def show(self, rev: str, path: str) -> str:
        """Return a file's contents at a commit in origin."""
        return git(self.origin, "show", f"{rev}:{path}")

    def develop_merge(self, *parents: str) -> str:
        """Check origin's develop is the merge-back of these parents; return it."""
        merge = self.remote_ref("refs/heads/develop")
        rev_list = git(self.origin, "rev-list", "--parents", "-n", "1", merge)
        assert rev_list.split()[1:] == list(parents)
        assert git(self.origin, "log", "-1", "--format=%B", merge) == _MERGE_MSG
        return merge


def _make_fakebin(fakebin: Path) -> None:
    fakebin.mkdir()
    gh = fakebin / "gh"
    gh.write_text(_FAKE_GH.format(python=sys.executable))
    gh.chmod(0o755)
    curl = fakebin / "curl"
    curl.write_text(_FAKE_CURL.format(python=sys.executable))
    curl.chmod(0o755)
    # The script runs python3 bin/release_info.py; use this interpreter.
    (fakebin / "python3").symlink_to(sys.executable)


def make_release(tmp_path: Path) -> Release:
    """Build an origin with v1.2.2 on both branches, then a v1.2.3 squash on main."""
    origin = tmp_path / "origin.git"
    seed = tmp_path / "seed"
    clone = tmp_path / "clone"
    git(tmp_path, "init", "-q", "--bare", "-b", "main", str(origin))
    git(tmp_path, "init", "-q", "-b", "main", str(seed))
    git(seed, "remote", "add", "origin", str(origin))
    base = commit(
        seed,
        "v1.2.2",
        {
            "pyproject.toml": pyproject("1.2.2"),
            "NEWS.md": _news(_NEWS_122),
            "app.txt": "one\n",
        },
    )
    git(seed, "switch", "-q", "-c", "develop")
    develop = commit(
        seed,
        "Release 1.2.3",
        {
            "pyproject.toml": pyproject("1.2.3"),
            "NEWS.md": _news(_NEWS_123, _NEWS_122),
            "app.txt": "two\n",
        },
    )
    # The squash merge: develop's tree, main's parent.
    tree = git(seed, "rev-parse", "develop^{tree}")
    main = git(seed, "commit-tree", tree, "-p", base, "-m", "v1.2.3 (#1)")
    git(seed, "branch", "-f", "main", main)
    git(seed, "push", "-q", "origin", "main", "develop")
    git(tmp_path, "clone", "-q", str(origin), str(clone))
    _make_fakebin(tmp_path / "fakebin")
    (tmp_path / "script-tmp").mkdir()
    return Release(tmp_path, origin, seed, clone, base, develop, main)
