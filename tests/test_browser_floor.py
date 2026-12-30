"""
The browser floor that web ships, and what follows it.

.browserslistrc declares the oldest browsers web code must run on.
cfg/browser-floor.js reads it, and browserFloor() in the shipped ESLint web
config forbids the APIs that floor lacks and turns off the rules whose fixes
introduce them. These tests run both as a child project has them.
"""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parent.parent
_WEB = _ROOT / "copy" / "web"
_BASE_CONFIG = _ROOT / "copy" / "node_root" / "cfg" / "eslint.config.base.js"
_RC = ".browserslistrc"
_NODE_MODULES = _ROOT / "node_modules"
_ESLINT = _NODE_MODULES / "eslint" / "bin" / "eslint.js"
_NODE = shutil.which("node") or ""
_ERROR = 2
_OFF = 0

_CONFIG = """\
import baseConfig from "./cfg/eslint.config.base.js";
import webConfig, { browserFloor } from "./cfg/eslint.config.web.js";

export default [
  ...baseConfig,
  ...webConfig,
  ...browserFloor(["src/**/*.{js,vue}"]),
];
"""

# Rules of each kind that the shipped floor leaves on, and ones it turns off.
_ON = (
    "compat/compat",
    "es-x/no-iterator-prototype-map",
    "es-x/no-object-groupby",
    "es-x/no-promise-try",
    "es-x/no-promise-withresolvers",
    "es-x/no-regexp-v-flag",
    "es-x/no-set-prototype-union",
    "es-x/no-temporal",
    "unicorn/no-array-sort",
    "unicorn/prefer-abort-signal-timeout",
    "unicorn/prefer-array-from-async",
)
_TURNED_OFF = (
    "es-x/no-array-fromasync",
    "es-x/no-array-prototype-tosorted",
    "es-x/no-intl-durationformat",
    "regexp/require-unicode-sets-regexp",
    "unicorn/prefer-dom-node-html-methods",
    "unicorn/prefer-iterator-helpers",
    "unicorn/prefer-iterator-zip",
    "unicorn/prefer-promise-with-resolvers",
    "unicorn/prefer-set-methods",
    "unicorn/prefer-url-can-parse",
)

# Each line of code the floor forbids, and the rule that says so.
_FORBIDDEN = {
    "/[a-z]/v;": "es-x/no-regexp-v-flag",
    "Promise.withResolvers();": "es-x/no-promise-withresolvers",
    "Object.groupBy(items, key);": "es-x/no-object-groupby",
    "items.union(key);": "es-x/no-set-prototype-union",
    "items.getOrInsert(key, 1);": "es-x/no-map-prototype-getorinsert",
    "new Map().values().map(key);": "es-x/no-iterator-prototype-map",
    "Iterator.zip([items, key]);": "es-x/no-iterator-zip",
}
# APIs the floor has, and generic names on receivers of unknown type.
_ALLOWED = """\
items.toSorted();
items.toReversed();
Array.fromAsync(items);
AbortSignal.timeout(1);
new Intl.DurationFormat("en");
items.map(key);
items.toArray();
document.body.innerHTML;
"""

pytestmark = pytest.mark.skipif(
    not (_NODE and _ESLINT.is_file()), reason="needs node and bun install"
)


@pytest.fixture
def child(tmp_path: Path) -> Path:
    """Return a project with web's files and a config that uses the floor."""
    project = tmp_path / "project"
    _WEB.copy(project)
    _BASE_CONFIG.copy(project / "cfg" / _BASE_CONFIG.name)
    (project / "node_modules").symlink_to(_NODE_MODULES)
    (project / "package.json").write_text('{ "type": "module" }\n')
    (project / "eslint.config.js").write_text(_CONFIG)
    (project / "src").mkdir()
    return project


def _node(cwd: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [_NODE, *args], check=False, capture_output=True, cwd=cwd, text=True
    )


def _severities(child: Path, probe: str) -> dict[str, int]:
    """Return the severity of every rule that ESLint resolves for probe."""
    result = _node(child, str(_ESLINT), "--print-config", probe)
    assert result.returncode == 0, result.stderr
    rules = json.loads(result.stdout)["rules"]
    return {name: entry[0] for name, entry in rules.items()}


def _lint(child: Path, code: str) -> dict[int, set[str]]:
    """Lint code as a browser file and return the rules reported on each line."""
    probe = child / "src" / "probe.js"
    probe.write_text(code)
    result = _node(child, str(_ESLINT), "--format", "json", str(probe))
    assert result.stdout, result.stderr
    reported: dict[int, set[str]] = {}
    for message in json.loads(result.stdout)[0]["messages"]:
        reported.setdefault(message["line"], set()).add(message["ruleId"])
    return reported


def _raise_safari(child: Path, version: str) -> None:
    rc = child / _RC
    rc.write_text(rc.read_text().replace(">= 16.6", f">= {version}"))


def _eval(child: Path, expression: str) -> object:
    """Evaluate a JavaScript expression with browser-floor.js imported as floor."""
    script = (
        'const floor = await import("./cfg/browser-floor.js");'
        f"console.log(JSON.stringify({expression}));"
    )
    result = _node(child, "--input-type=module", "--eval", script)
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


# ---------------------------------------------------------------------------
# browserFloor
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("probe", ["src/probe.js", "src/probe.vue"])
def test_floor_rules_follow_the_floor(child: Path, probe: str) -> None:
    """An API the floor lacks is forbidden and nothing prefers it, in .vue too."""
    severities = _severities(child, probe)

    assert {rule: severities[rule] for rule in _ON} == dict.fromkeys(_ON, _ERROR)
    assert {rule: severities[rule] for rule in _TURNED_OFF} == dict.fromkeys(
        _TURNED_OFF, _OFF
    )


def test_floor_leaves_other_files_alone(child: Path) -> None:
    """A Node script outside the globs may use newer APIs."""
    severities = _severities(child, "vite.config.js")

    assert not [rule for rule in severities if rule.startswith("es-x/")]
    assert severities["unicorn/prefer-promise-with-resolvers"] == _ERROR


def test_lint_reports_only_what_the_floor_lacks(child: Path) -> None:
    """Forbidden APIs error on their line; allowed ones and plain names pass."""
    reported = _lint(child, "\n".join([*_FORBIDDEN, _ALLOWED]))

    for line, rule in enumerate(_FORBIDDEN.values(), start=1):
        assert rule in reported[line]
    floor_rules = {"compat/compat", *_ON, *_TURNED_OFF, *_FORBIDDEN.values()}
    for line, rules in reported.items():
        if line > len(_FORBIDDEN):
            assert not rules & floor_rules, line


def test_raising_the_floor_swaps_the_rules(child: Path) -> None:
    """Safari 17.4 has Promise.withResolvers, so it goes from forbidden to preferred."""
    _raise_safari(child, "17.4")

    severities = _severities(child, "src/probe.js")

    assert severities["es-x/no-promise-withresolvers"] == _OFF
    assert severities["unicorn/prefer-promise-with-resolvers"] == _ERROR
    # Promise.try came in Safari 18.2.
    assert severities["es-x/no-promise-try"] == _ERROR
    assert severities["unicorn/prefer-promise-try"] == _OFF


def test_a_feature_mdn_lacks_fails_the_config(child: Path) -> None:
    """A misspelled or renamed MDN key must not leave its API unchecked."""
    config = child / "cfg" / "eslint.config.web.js"
    config.write_text(config.read_text().replace("Promise.try", "Promise.attempt"))

    result = _node(child, str(_ESLINT), "--print-config", "src/probe.js")

    assert result.returncode
    assert 'no "javascript.builtins.Promise.attempt"' in result.stderr


# ---------------------------------------------------------------------------
# browser-floor.js
# ---------------------------------------------------------------------------


def test_reader_exports_the_shipped_floor(child: Path) -> None:
    """The names and shapes that ESLint configs and Vite configs import."""
    assert _eval(child, "[floor.QUERIES, floor.FLOOR, floor.BUILD_TARGET]") == [
        ["iOS >= 16.6", "Safari >= 16.6", "Chrome >= 138", "Firefox >= 140"],
        {"chrome": "138", "firefox": "140", "safari": "16.6", "safari_ios": "16.6"},
        ["chrome138", "firefox140", "ios16.6", "safari16.6"],
    ]


def test_reader_takes_browserslist_spellings(child: Path) -> None:
    """Names match in any case, and comments may follow a query."""
    (child / "rc").write_text("ios_saf >= 17 # why\n\n  CHROME>=140\nEdge >= 141\n")

    assert _eval(child, 'floor.readFloor("rc")') == {
        "buildTarget": ["chrome140", "edge141", "ios17"],
        "floor": {"safari_ios": "17", "chrome": "140", "edge": "141"},
        "queries": ["ios_saf >= 17", "CHROME>=140", "Edge >= 141"],
    }


@pytest.mark.parametrize(
    ("line", "message"),
    [
        ("last 2 versions", '"last 2 versions" is not "<browser> >= <version>"'),
        ("Safari > 16.6", '"Safari > 16.6" is not "<browser> >= <version>"'),
        ("Netscape >= 4", 'unknown browser "Netscape"; add it to ENGINES'),
    ],
)
def test_reader_refuses_other_lines(child: Path, line: str, message: str) -> None:
    """A query it cannot turn into a floor names itself, not a silent skip."""
    (child / _RC).write_text(f"iOS >= 16.6\n{line}\n")

    result = _node(child, "cfg/browser-floor.js")

    assert result.returncode
    assert message in result.stderr


@pytest.mark.parametrize(
    ("statement", "supported"),
    [
        ({"version_added": "16.6"}, True),
        ({"version_added": "16"}, True),
        ({"version_added": "≤16.6"}, True),
        # Compared by part, not as decimals: 16.10 is a later release than 16.6.
        ({"version_added": "16.10"}, False),
        ({"version_added": "17"}, False),
        ({"version_added": "preview"}, False),
        ({"version_added": False}, False),
        ({"version_added": "15", "flags": [{}]}, False),
        ({"version_added": "15", "partial_implementation": True}, False),
        ({"version_added": "15", "prefix": "webkit"}, False),
        ({"version_added": "15", "alternative_name": "old"}, False),
        ({"version_added": "15", "version_removed": "16"}, False),
        ([{"version_added": "17"}, {"version_added": "15", "prefix": "x"}], False),
        ([{"version_added": "16"}, {"version_added": "15", "prefix": "x"}], True),
        (None, False),
    ],
)
def test_supports_reads_mdn_statements(
    child: Path, statement: dict | list | None, *, supported: bool
) -> None:
    """Only a plain, shipped and unremoved statement at the floor counts."""
    support = {} if statement is None else {"safari": statement}
    call = f'floor.supports({json.dumps(support)}, {{ safari: "16.6" }})'

    assert _eval(child, call) is supported
