"""
copy/python/bin/release_discord.py: the Discord message announcing a release.

bin/release-tag.sh announce posts what this prints; its tests cover the post.
"""

import importlib.util
import json
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_SCRIPT = _ROOT / "copy" / "python" / "bin" / "release_discord.py"
_SPEC = importlib.util.spec_from_file_location("release_discord", _SCRIPT)
assert _SPEC
assert _SPEC.loader
release_discord = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = release_discord
_SPEC.loader.exec_module(release_discord)

_URL = "https://github.com/example/demo/releases/tag/v1.2.3"

# The shapes the four projects' NEWS files use, hard-wrapped at 80 columns.
_NEWS = """\
### 💥 Breaking Changes

> [!WARNING]
>
> - Requires Python 3.11 or later, and a much longer item that wraps onto
>   a second line.
> - Short item.

### ✨ Added

- A feature with a long description that runs past eighty columns and so
  wraps onto a continuation line.
- Search indexing:
    - A nested item that also wraps past the end of the line and continues
      here.
    - Another nested item.
- Thanks @someone for [the report](https://example.com/issues/1).

A plain paragraph
that wraps.

### 🗑️ Deprecated

> [!NOTE]
>
> - The `cbl` format key, removed in 6.0. Use `cbi`.
"""

_DISCORD = """\
### 💥 Breaking Changes

> ⚠️ **Warning**
> - Requires Python 3.11 or later, and a much longer item that wraps onto a \
second line.
> - Short item.

### ✨ Added

- A feature with a long description that runs past eighty columns and so wraps \
onto a continuation line.
- Search indexing:
    - A nested item that also wraps past the end of the line and continues here.
    - Another nested item.
- Thanks @someone for [the report](https://example.com/issues/1).

A plain paragraph that wraps.

### 🗑️ Deprecated

> ℹ️ **Note**
> - The `cbl` format key, removed in 6.0. Use `cbi`."""  # noqa: RUF001


# ---------------------------------------------------------------------------
# Markdown for Discord
# ---------------------------------------------------------------------------


def test_news_section_for_discord() -> None:
    """Wrapped lines join; bullets, headings and blank lines keep their own."""
    assert release_discord.to_discord(_NEWS) == _DISCORD


@pytest.mark.parametrize(
    ("kind", "label"),
    [
        ("WARNING", "⚠️ **Warning**"),
        ("CAUTION", "🛑 **Caution**"),
        ("NOTE", "ℹ️ **Note**"),  # noqa: RUF001
        ("TIP", "💡 **Tip**"),
        ("IMPORTANT", "❗ **Important**"),
    ],
)
def test_callout_labels(kind: str, label: str) -> None:
    """Every GitHub callout becomes a bold label; the bare > after it goes."""
    news = f"> [!{kind}]\n>\n> The reader does not open comics.\n"
    expected = f"> {label}\n> The reader does not open comics."
    assert release_discord.to_discord(news) == expected


def test_unknown_callout_and_plain_quotes_are_text() -> None:
    """Only the five callouts are labelled; a bare > inside a quote is kept."""
    news = "> [!BOGUS]\n>\n> One\n> two.\n>\n> Three.\n"
    expected = "> [!BOGUS]\n> \n> One two.\n> \n> Three."
    assert release_discord.to_discord(news) == expected


def test_quote_depth_change_starts_a_line() -> None:
    """A deeper quote, or leaving the quote, never joins the line before."""
    news = "> Outer\n> > inner\n> > wraps\n> outer again\nplain\n"
    expected = "> Outer\n> > inner wraps\n> outer again\nplain"
    assert release_discord.to_discord(news) == expected


def test_fences_are_left_alone() -> None:
    """Nothing inside a code fence is joined, and the fence ends any line."""
    news = "Run\nthis:\n```\nmake\n  install\n```\nthen\nthat.\n"
    expected = "Run this:\n```\nmake\n  install\n```\nthen that."
    assert release_discord.to_discord(news) == expected


def test_headings_pass_through() -> None:
    """Headings keep their own line and never take a continuation."""
    news = "### 🐛 Fixed\nnot a continuation\n"
    assert release_discord.to_discord(news) == "### 🐛 Fixed\nnot a continuation"
    assert release_discord.heading("### 🐛 Fixed ") == "### 🐛 Fixed"


def test_ordered_items_and_issue_refs() -> None:
    """A numbered item starts a line; a wrapped #123 is no heading."""
    news = "1. One\n   wraps\n2. Two, fixing\n#123.\n"
    expected = "1. One wraps\n2. Two, fixing #123."
    assert release_discord.to_discord(news) == expected


# ---------------------------------------------------------------------------
# Limits
# ---------------------------------------------------------------------------


def test_discord_length_counts_utf16() -> None:
    """An emoji outside the BMP counts as two, as Discord counts it."""
    assert release_discord.discord_length("abc") == 3  # noqa: PLR2004
    assert release_discord.discord_length("🐛") == 2  # noqa: PLR2004


def test_long_section_is_cut_at_a_line_and_linked() -> None:
    """Over the limit, whole lines are kept and the full notes are linked."""
    limit = release_discord.DESCRIPTION_LIMIT
    lines = [f"- Item {index:04} " + "x" * 80 for index in range(60)]
    description = "\n".join(lines)
    assert release_discord.discord_length(description) > limit

    fitted = release_discord.fit(description, _URL)

    kept, link = fitted.split("\n\n")
    assert link == f"[Full release notes]({_URL})"
    assert release_discord.discord_length(fitted) <= limit
    kept_lines = kept.split("\n")
    assert kept_lines == lines[: len(kept_lines)]
    one_more = "\n".join([*kept_lines, lines[len(kept_lines)]])
    assert release_discord.discord_length(f"{one_more}\n\n{link}") > limit


def test_emoji_count_double_toward_the_limit() -> None:
    """A description of emoji fits by Discord's count, not by code points."""
    limit = release_discord.DESCRIPTION_LIMIT
    description = "\n".join("🐛" * 99 for _ in range(30))
    assert len(description) <= limit
    fitted = release_discord.fit(description, _URL)
    assert fitted.endswith(f"[Full release notes]({_URL})")
    assert release_discord.discord_length(fitted) <= limit


def test_short_section_is_untouched() -> None:
    """A section within the limit is not cut."""
    assert release_discord.fit("- One\n- Two", _URL) == "- One\n- Two"


def test_long_title_is_clipped() -> None:
    """The embed title stays within Discord's 256."""
    title = release_discord.clip("demo v1.2.3 - " + "Long " * 100, 256)
    assert release_discord.discord_length(title) == 256  # noqa: PLR2004
    assert title.endswith("…")
    assert release_discord.clip("demo v1.2.3", 256) == "demo v1.2.3"


# ---------------------------------------------------------------------------
# The payload and the command line
# ---------------------------------------------------------------------------


def test_payload() -> None:
    """One linked embed and no mentions."""
    payload = release_discord.build_payload("demo", "v1.2.3 - Sub", _URL, "- New\n")
    assert payload == {
        "embeds": [
            {
                "title": "demo v1.2.3 - Sub",
                "url": _URL,
                "description": "- New",
                "color": release_discord.EMBED_COLOR,
            }
        ],
        "allowed_mentions": {"parse": []},
    }


def test_payload_without_a_name() -> None:
    """A pyproject.toml without a name leaves the release title alone."""
    payload = release_discord.build_payload("", "v1.2.3", _URL, "- New\n")
    assert payload["embeds"][0]["title"] == "v1.2.3"


def test_cli_prints_json(tmp_path: Path, capsys: pytest.CaptureFixture) -> None:
    """The command prints the webhook JSON, emoji and all."""
    notes = tmp_path / "notes.md"
    notes.write_text(_NEWS)
    argv = ["--name", "demo", "--title", "v1.2.3", "--url", _URL]
    argv += ["--notes-file", str(notes)]

    assert release_discord.main(argv) == 0

    payload = json.loads(capsys.readouterr().out)
    assert payload["embeds"][0]["description"] == _DISCORD


def test_cli_missing_notes(
    tmp_path: Path, capsys: pytest.CaptureFixture, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A missing notes file exits 2 with a GitHub error annotation."""
    monkeypatch.setenv("GITHUB_ACTIONS", "true")
    argv = ["--name", "demo", "--title", "v1.2.3", "--url", _URL]
    argv += ["--notes-file", str(tmp_path / "missing.md")]

    assert release_discord.main(argv) == release_discord.EXIT_CONTENT_ERROR

    captured = capsys.readouterr()
    assert not captured.out
    assert captured.err.startswith("::error::")
