"""Decode one npm packument. Tags are mutable aliases and do not describe release stability."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from npm.semver import Version, engine_range, parse

PACKAGE = "@deepseek-ai/dsh"
DEFAULT_REGISTRY = "https://registry.npmjs.org"


@dataclass(frozen=True)
class Release:
    version: Version
    engine: str | None
    date: str | None
    deprecated: str | None = None

    @property
    def usable(self) -> bool:
        return self.engine is None or engine_range(self.engine) is not None

    @property
    def specifier(self) -> str:
        return f"{PACKAGE}@{self.version.text}"


def decode(document: Any) -> list[Release]:
    versions = document.get("versions") if isinstance(document, dict) else None
    if not isinstance(versions, dict):
        return []
    dates = document.get("time")
    releases = []
    for raw, record in versions.items():
        version = parse(raw)
        if version is None or not isinstance(record, dict) or record.get("version", raw) != raw:
            continue
        engines = record.get("engines")
        requirement = engines.get("node") if isinstance(engines, dict) else None
        date = dates.get(raw) if isinstance(dates, dict) else None
        deprecated = record.get("deprecated")
        releases.append(
            Release(
                version,
                str(requirement).strip() if requirement is not None else None,
                date if isinstance(date, str) else None,
                deprecated if isinstance(deprecated, str) else None,
            )
        )
    return sorted(releases, key=lambda row: row.version, reverse=True)
