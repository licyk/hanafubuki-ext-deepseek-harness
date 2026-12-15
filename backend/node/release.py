"""Turn a selected index row into a verified, exact archive."""

import re
from dataclasses import dataclass, replace

from node.index import Entry
from node.platforms import DEFAULT_MIRROR, ReleaseError, Target


@dataclass(frozen=True)
class NodeRelease:
    version: str
    filename: str
    url: str
    sha256: str = ""


def archive(entry: Entry, target: Target, mirror: str = DEFAULT_MIRROR) -> NodeRelease:
    text = entry.version.text
    name = f"node-v{text}-{target.archive}.{target.extension}"
    return NodeRelease(text, name, f"{mirror.rstrip('/')}/v{text}/{name}")


def shasums_url(release: NodeRelease) -> str:
    return release.url.rsplit("/", 1)[0] + "/SHASUMS256.txt"


def with_digest(release: NodeRelease, shasums: str) -> NodeRelease:
    # Some older releases only have a gzip tarball.
    names = [release.filename]
    if release.filename.endswith(".tar.xz"):
        names.append(release.filename.removesuffix(".xz") + ".gz")
    table = {}
    for line in shasums.splitlines():
        parts = line.split()
        if len(parts) == 2 and re.fullmatch("[a-fA-F0-9]{64}", parts[0]):
            table[parts[1].removeprefix("*")] = parts[0].lower()
    for name in names:
        if name in table:
            return replace(release, filename=name, url=release.url.rsplit("/", 1)[0] + "/" + name, sha256=table[name])
    raise ReleaseError(
        f"SHASUMS256.txt of Node.js {release.version} does not list a valid SHA-256 for {release.filename}"
    )
