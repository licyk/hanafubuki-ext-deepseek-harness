"""A single sorted catalogue for the wizard, management and normal updates."""

from dataclasses import dataclass

from npm.registry import Release
from npm.semver import parse


@dataclass(frozen=True)
class Catalog:
    releases: list[Release]

    @property
    def stable(self) -> Release | None:
        return next((row for row in self.releases if not row.version.preview), None)

    def find(self, text: str) -> Release | None:
        return next((row for row in self.releases if row.version.text == text), None)

    def newer(self, installed: str | None) -> bool:
        current = parse(installed)
        stable = self.stable
        return current is not None and stable is not None and stable.version.compare(current) > 0

    def resolve(self, selection: str, *, update: bool = False, installed: str | None = None) -> Release:
        """A normal update ignores pins and cannot downgrade a newer preview."""
        if update or not selection:
            target = self.stable
            if target is None:
                raise SelectionError("noStable")
            if update and not self.newer(installed):
                raise SelectionError("alreadyCurrent" if parse(installed) else "missingVersion")
        else:
            target = self.find(selection)
            if not target:
                raise SelectionError("withdrawn", selection)
        if not target.usable:
            raise SelectionError("invalidRange", target.engine)
        return target


class SelectionError(ValueError):
    def __init__(self, key: str, value: str | None = None):
        super().__init__(key)
        self.key = key
        self.value = value
