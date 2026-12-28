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

    def latest(self, previews: bool) -> Release | None:
        """The release an update may reach: the highest one, or the highest stable.

        Args:
            previews: Whether prereleases are targets too.

        Returns:
            The newest release, or ``None`` when the filtered catalogue is empty.
        """
        return self.releases[0] if previews else self.stable

    def find(self, text: str) -> Release | None:
        return next((row for row in self.releases if row.version.text == text), None)

    def newer(self, installed: str | None, previews: bool = False) -> bool:
        current = parse(installed)
        target = self.latest(previews)
        return current is not None and target is not None and target.version.compare(current) > 0

    def resolve(
        self, selection: str, *, update: bool = False, installed: str | None = None, previews: bool = False
    ) -> Release:
        """A named release resolves as itself on an update too: pinning a version is switching, not tracking.

        An unnamed update reaches the catalogue's latest target and never
        moves a newer installation backwards.
        """
        if not selection:
            target = self.latest(previews)
            if target is None:
                raise SelectionError("noStable")
            if update and not self.newer(installed, previews):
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
