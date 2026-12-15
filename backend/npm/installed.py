"""Read installed facts from the package instead of assuming the last plan succeeded."""

import json
from pathlib import Path

from npm.registry import PACKAGE, Release, decode


def installed(path: Path) -> Release | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(data, dict) or data.get("name") != PACKAGE or not isinstance(data.get("version"), str):
        return None
    items = decode({"versions": {data["version"]: data}})
    return items[0] if items else None
