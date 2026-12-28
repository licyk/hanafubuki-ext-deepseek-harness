"""Release policy against registry records, distinct from npm's mutable tags."""

import pytest

from npm.registry import decode
from npm.releases import Catalog, SelectionError
from npm.semver import parse, satisfies


def version(value):
    parsed = parse(value)
    assert parsed is not None
    return parsed


def test_precedence_and_exact_syntax():
    ordered = ["1.2.3-1", "1.2.3-foo.bar", "1.2.3-foo-bar", "1.2.3-rc.2", "1.2.3-rc.10", "1.2.3"]
    assert [v.text for v in sorted(map(version, reversed(ordered)))] == ordered
    assert version("1.2.3+linux").compare(version("1.2.3+win")) == 0
    assert not version("1.2.3+rc.1").preview
    for raw in [
        "1.02.3",
        "1.2.3-01",
        "1.0.0-",
        "1.0.0-alpha..a",
        "next",
        "v1.2.3",
        "1.2",
        "1.x",
        "^1.0.0",
        "file:pkg",
        "https://x",
        "1.2.3\n",
        None,
        [],
        "9007199254740992.0.0",
    ]:
        assert parse(raw) is None


def test_engines_use_npm_range_grammar():
    for raw, ok in [
        ("24.22.2", False),
        ("24.22.3", True),
        ("25.8.0", False),
        ("26.13.0", False),
        ("26.13.1", True),
        ("27.0.0-rc.1", False),
    ]:
        assert satisfies(version(raw), "^24.22.3 || >=26.13.1") is ok
    assert satisfies(version("20.1.2"), "18 - 21")
    assert satisfies(version("20.1.2"), None)
    assert not satisfies(version("20.1.2"), "not a range")


def test_all_previews_never_install_automatically():
    data = {
        "versions": {"0.2.3-rc.1": {}, "0.5.0-alpha.1": {}, "invalid": {}, "1.0.0": None},
        "dist-tags": {"latest": "0.2.3-rc.1", "next": "0.2.3-rc.1"},
    }
    catalog = Catalog(decode(data))
    assert catalog.stable is None
    assert not catalog.newer("0.1.0")
    assert catalog.resolve("0.2.3-rc.1").specifier == "@deepseek-ai/dsh@0.2.3-rc.1"
    assert catalog.resolve("0.2.3-rc.1", update=True).specifier == "@deepseek-ai/dsh@0.2.3-rc.1"
    for choice, update in [("", False), ("", True)]:
        with pytest.raises(SelectionError, match="noStable"):
            catalog.resolve(choice, update=update, installed="0.1.0")


def test_sorted_mixed_catalogue_and_update_policy():
    data = {
        "versions": {
            "1.0.0": {},
            "2.0.0-rc.2": {},
            "1.0.1": {"engines": {"node": ">=24"}},
            "2.0.0-rc.10": {},
            "bad": {},
            "3.0.0": {"version": "1.0.0"},
        },
        "time": {"1.0.1": "2026-01-01"},
    }
    catalog = Catalog(decode(data))
    assert [x.version.text for x in catalog.releases] == ["2.0.0-rc.10", "2.0.0-rc.2", "1.0.1", "1.0.0"]
    stable = catalog.resolve("")
    assert stable.engine == ">=24" and stable.date == "2026-01-01"
    # An update naming a release resolves it, pins and all: naming is switching.
    assert catalog.resolve("2.0.0-rc.2", update=True, installed="1.0.1").specifier.endswith("@2.0.0-rc.2")
    # An unnamed update keeps the tracking policy: never below a newer install.
    assert catalog.resolve("", update=True, installed="1.0.1-rc.1") == stable
    for current in ("2.0.0-rc.2", "1.0.1", "1.0.1+build"):
        with pytest.raises(SelectionError, match="alreadyCurrent"):
            catalog.resolve("", update=True, installed=current)
    for old in ("latest", "0.9.1"):
        with pytest.raises(SelectionError, match="withdrawn"):
            catalog.resolve(old)
    with pytest.raises(SelectionError, match="invalidRange"):
        Catalog(decode({"versions": {"1.0.2": {"engines": {"node": "bad"}}}})).resolve("")
