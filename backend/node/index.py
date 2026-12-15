"""Version facts from a Node distribution index, independent of the current machine."""

from dataclasses import dataclass
from typing import Any

from npm.semver import Version, parse


@dataclass(frozen=True)
class Entry:
    version: Version
    date: str
    lts: str
    npm: str
    files: frozenset[str]


def releases(document: Any) -> list[Entry]:
    entries = {}
    if not isinstance(document, list):
        return []
    for row in document:
        if not isinstance(row, dict):
            continue
        raw = row.get("version")
        version = parse(raw.removeprefix("v") if isinstance(raw, str) else None)
        if version is None:
            continue
        files = row.get("files")
        keys = frozenset(item for item in files if isinstance(item, str)) if isinstance(files, list) else frozenset()
        lts = row.get("lts")
        entries[version.text] = Entry(
            version,
            str(row.get("date") or ""),
            lts if isinstance(lts, str) else ("LTS" if lts is True else ""),
            str(row.get("npm") or ""),
            keys,
        )
    return sorted(entries.values(), key=lambda e: e.version, reverse=True)
