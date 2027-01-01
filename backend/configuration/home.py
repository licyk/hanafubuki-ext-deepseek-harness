"""Import missing configuration files in a host-owned maintenance step."""

from __future__ import annotations

import os
import shutil
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

DSH_HOME = "dsh-home"
AGENTS_HOME = "agents-home"


@dataclass(frozen=True)
class Copy:
    source: Path
    target: Path


def linked(path: Path) -> bool:
    # A Windows junction is another way a directory can lead out of the instance.
    return path.is_symlink() or (os.name == "nt" and bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400))


def managed_root(path: Path) -> Path | None:
    """Resolve an authoritative host root without accepting user-created links.

    Windows DOS 8.3 spellings resolve to long names without being symlinks.
    macOS exposes /var, /tmp and /etc through fixed /private aliases. Reject
    other links/reparse points, even at ancestors, and use the canonical path
    for every destination. No relative traversal or linked root is accepted.
    """
    if not path.is_absolute() or ".." in path.parts:
        return None
    try:
        if not path.is_dir() or linked(path):
            return None
        for parent in path.parents:
            if not linked(parent):
                continue
            if (
                sys.platform == "darwin"
                and parent in (Path("/var"), Path("/tmp"), Path("/etc"))
                and parent.resolve(strict=True) == Path("/private") / parent.name
            ):
                continue
            return None
        return path.resolve(strict=True)
    except (OSError, RuntimeError):
        return None


def copies(root: Path, user: Path | None = None) -> list[Copy]:
    base = user or Path.home()
    return [
        Copy(base / source, root / target)
        for source, target in ((".dsh", DSH_HOME), (".agents", AGENTS_HOME))
        if (base / source).is_dir() and not linked(base / source)
    ]


class CopyInterrupted(RuntimeError):
    """The user cancelled or the time bound was reached."""


def copy_missing(source: Path, target: Path, check: Callable[[], None] = lambda: None) -> tuple[int, int]:
    check()
    copied = skipped = 0
    if linked(source) or (os.path.lexists(target) and linked(target)):
        return 0, 1
    source_path, target_path = source.resolve(), target.resolve()
    if source_path.is_relative_to(target_path) or target_path.is_relative_to(source_path):
        # Never recursively import a source into itself or overwrite its ancestors.
        return 0, 1
    try:
        target.mkdir(parents=True, exist_ok=True)
        children = list(source.iterdir())
    except OSError:
        return 0, 1
    for item in children:
        check()
        destination = target / item.name
        try:
            if linked(item):
                skipped += 1
            elif item.is_dir():
                done, failed = copy_missing(item, destination, check)
                copied += done
                skipped += failed
            elif item.is_file() and not os.path.lexists(destination):
                # Exclusive creation never overwrites an existing file. If interrupted,
                # remove only the incomplete file this invocation created.
                created = None
                try:
                    with item.open("rb") as src, destination.open("xb") as dst:
                        created = os.fstat(dst.fileno())
                        while True:
                            check()
                            chunk = src.read(1024 * 1024)
                            if not chunk:
                                break
                            dst.write(chunk)
                        check()
                    shutil.copymode(item, destination)
                    copied += 1
                except (CopyInterrupted, OSError):
                    if created is not None:
                        try:
                            if not linked(destination) and os.path.samestat(created, destination.stat()):
                                destination.unlink()
                        except OSError:
                            pass
                    raise
        except OSError:
            skipped += 1
    return copied, skipped


def main(root: Path) -> None:
    copied = skipped = 0
    for job in copies(root):
        done, failed = copy_missing(job.source, job.target)
        copied += done
        skipped += failed
    print(f"Copied {copied} files. Skipped {skipped} links or unreadable entries.")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
