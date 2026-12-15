"""Form inputs are policies. A concrete npm argument is built only after resolution."""

from node.selector import parse_selector
from npm.semver import parse


def selected(values: dict[str, object], key: str) -> str:
    raw = values.get(key)
    return raw.strip() if isinstance(raw, str) else ""


def issues(values: dict[str, object]) -> dict[str, str]:
    errors = {}
    version = selected(values, "version")
    if version and not parse(version):
        errors["version"] = "version"
    if parse_selector(selected(values, "nodeVersion")) is None:
        errors["nodeVersion"] = "nodeVersion"
    return errors
