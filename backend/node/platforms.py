"""Node distribution platform keys differ from archive names on macOS and Windows."""

import platform as host_platform
from dataclasses import dataclass
from pathlib import Path

DEFAULT_MIRROR = "https://nodejs.org/dist"
# An alternative mirror a musl user can explicitly select.
MUSL_MIRROR = "https://unofficial-builds.nodejs.org/download/release"

# Per Hanafubuki's platform name: the index's `files` key, the archive's
# platform part and its extension.
_ARCHIVES = {
    "linux": ("linux-{arch}", "linux-{arch}", "tar.xz"),
    "macos": ("osx-{arch}-tar", "darwin-{arch}", "tar.xz"),
    "windows": ("win-{arch}-zip", "win-{arch}", "zip"),
}
_ARCHES = {"x86_64": "x64", "amd64": "x64", "x64": "x64", "aarch64": "arm64", "arm64": "arm64"}


class ReleaseError(Exception):
    """No release answers the spec on this platform."""


def machine_arch(machine: str | None = None) -> str:
    """Node's name for this machine's architecture (``x64``, ``arm64``)."""
    name = (machine if machine is not None else host_platform.machine()).lower()
    arch = _ARCHES.get(name)
    if arch is None:
        raise ReleaseError(f"Node.js has no build for this machine ({name or 'unknown'})")
    return arch


def machine_libc() -> str:
    """This Linux's C library: ``musl`` (Alpine and the like) or ``glibc``.

    ``platform.libc_ver`` names glibc from the interpreter's own binary; a
    musl system is told by its dynamic loader.
    """
    if host_platform.libc_ver()[0] == "glibc":
        return "glibc"
    return "musl" if any(Path("/lib").glob("ld-musl-*")) else "glibc"


@dataclass(frozen=True)
class Target:
    key: str
    archive: str
    extension: str

    @classmethod
    def for_platform(cls, platform: str, arch: str, libc: str = "glibc") -> "Target":
        if platform not in _ARCHIVES:
            raise ReleaseError(f"Node.js has no build for {platform}")
        part = arch + "-musl" if platform == "linux" and libc == "musl" else arch
        key, name, extension = (template.format(arch=part) for template in _ARCHIVES[platform])
        return cls(key, name, extension)

    @classmethod
    def current(cls, platform: str) -> "Target":
        return cls.for_platform(platform, machine_arch(), machine_libc() if platform == "linux" else "glibc")
