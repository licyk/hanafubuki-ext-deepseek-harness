"""npm version precedence and Node engine ranges. The Python package analyzer uses PEP 440."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import nodesemver

MAX_SAFE_INTEGER = (1 << 53) - 1


@dataclass(frozen=True)
class Version:
    text: str
    parsed: nodesemver.SemVer

    @property
    def preview(self) -> bool:
        return bool(self.parsed.prerelease)

    def compare(self, other: Version) -> int:
        return self.parsed.compare(other.parsed)

    def __lt__(self, other: Version) -> bool:
        return self.compare(other) < 0


def parse(text: object) -> Version | None:
    """Only complete unprefixed registry versions. Node's v prefix belongs to its index reader."""
    if not isinstance(text, str) or not text or len(text) > 256 or not text.isascii() or not text[0].isdigit():
        return None
    if text != text.strip():
        return None
    parsed = nodesemver.parse(text, loose=False)
    if parsed is None or max(parsed.major, parsed.minor, parsed.patch) > MAX_SAFE_INTEGER:
        return None
    return Version(text, parsed)


@lru_cache(maxsize=128)
def engine_range(text: str) -> nodesemver.Range | None:
    try:
        return nodesemver.Range(text, loose=False)
    except (ValueError, TypeError, OverflowError):
        return None


def satisfies(version: Version, requirement: str | None) -> bool:
    if requirement is None:
        return True
    constraint = engine_range(requirement)
    return constraint is not None and constraint.test(version.parsed)
