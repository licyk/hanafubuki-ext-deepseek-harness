"""Validate the tag and the exact assets from the DSH release build."""

from __future__ import annotations

import argparse
import json
import re
import tomllib
import zipfile
from pathlib import Path

from package import ROOT, latest

EXTENSION_ID = "io.github.licyk.deepseek-harness"
UPDATE_URL = "https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/latest/download/latest.json"
STABLE_TAG = re.compile(r"v(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", re.ASCII)


def version_parts(tag: str) -> tuple[int, ...]:
    match = STABLE_TAG.fullmatch(tag)
    if match is None:
        raise ValueError(f"Expected a stable version tag vX.Y.Z, got {tag!r}")
    return tuple(map(int, match.groups()))


def release_tag(root: Path = ROOT, expected: str = "") -> str:
    manifest = tomllib.loads((root / "hanafubuki-extension.toml").read_text(encoding="utf-8"))
    if manifest["id"] != EXTENSION_ID or manifest["update"]["url"] != UPDATE_URL:
        raise ValueError("Release manifest extension ID or update URL is not the expected one")
    tag = f"v{manifest['version']}"
    version_parts(tag)
    if expected and expected != tag:
        raise ValueError(f"Tag {expected!r} does not match manifest version {tag!r}")
    return tag


def ensure_newer(tag: str, previous: str) -> None:
    if version_parts(tag) <= version_parts(previous):
        raise ValueError(f"Refusing to publish {tag} over the current release {previous}")


def verify_assets(directory: Path, expected: str = "", root: Path = ROOT) -> str:
    tag = release_tag(root, expected)
    version = tag[1:]
    archive = directory / f"{EXTENSION_ID}-{version}.zip"
    feed = directory / "latest.json"
    if {p.name for p in directory.iterdir()} != {archive.name, feed.name}:
        raise ValueError("Release directory must contain exactly the ZIP and latest.json")
    if json.loads(feed.read_text(encoding="utf-8")) != latest(archive, version, UPDATE_URL):
        raise ValueError("New update feed does not match the ZIP SHA256, version, URL or platform")
    with zipfile.ZipFile(archive) as bundle:
        if bundle.testzip() is not None:
            raise ValueError("Release ZIP is corrupt")
        if bundle.read("hanafubuki-extension.toml") != (root / "hanafubuki-extension.toml").read_bytes():
            raise ValueError("Packaged manifest does not match the tagged source")
    return tag


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    tag = commands.add_parser("tag")
    tag.add_argument("--expected", default="")
    verify = commands.add_parser("verify")
    verify.add_argument("--directory", required=True, type=Path)
    verify.add_argument("--tag", default="")
    newer = commands.add_parser("newer")
    newer.add_argument("--tag", required=True)
    newer.add_argument("--previous", required=True)
    args = parser.parse_args(argv)
    if args.command == "tag":
        print(release_tag(expected=args.expected))
    elif args.command == "verify":
        print(f"Verified release assets for {verify_assets(args.directory, args.tag)}")
    else:
        ensure_newer(args.tag, args.previous)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
