"""Resolve LTS, latest, a major or an exact version against a single sorted index."""

from __future__ import annotations

import re
from dataclasses import dataclass

from node.index import Entry
from node.platforms import MUSL_MIRROR, ReleaseError, Target
from npm.semver import parse, satisfies


@dataclass(frozen=True)
class Selector:
    text: str
    kind: str

    def matches(self, row: Entry) -> bool:
        if self.kind == "lts":
            return bool(row.lts)
        if self.kind == "latest":
            return True
        if self.kind == "major":
            return str(row.version.parsed.major) == self.text and not row.version.preview
        return self.text == row.version.text


def parse_selector(value: str) -> Selector | None:
    raw = value.strip()
    if not raw:
        return Selector("", "lts")
    if raw.lower() in ("lts", "latest"):
        return Selector(raw.lower(), raw.lower())
    raw = raw.removeprefix("v")
    if re.fullmatch(r"0|[1-9][0-9]*", raw):
        return Selector(raw, "major")
    return Selector(raw, "exact") if parse(raw) else None


def unavailable(row: Entry, target: Target, engine: str | None) -> str:
    if target.key not in row.files:
        return "platform"
    if not row.npm:
        return "npm"
    if not satisfies(row.version, engine):
        return "engine"
    return ""


def resolve(rows: list[Entry], requested: str, target: Target, engine: str | None, mirror: str) -> Entry:
    selector = parse_selector(requested)
    if selector is None:
        raise ReleaseError(f"Invalid Node.js selector: {requested}")
    reason = ""
    for row in rows:
        if selector.matches(row):
            issue = unavailable(row, target, engine)
            if not issue:
                return row
            reason = reason or issue
    hint = f" Try the musl mirror {MUSL_MIRROR}." if "musl" in target.key else ""
    constraint = f", engines.node {engine}" if engine else ""
    raise ReleaseError(
        f"No Node.js {requested or 'lts'} for {target.key}{constraint} on {mirror} ({reason or 'version'}).{hint}"
    )
