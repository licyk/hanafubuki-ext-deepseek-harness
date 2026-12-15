"""Read extension settings once per request, including immediately after a settings change."""

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

from hanafubuki_extension import INVALID_PARAMS, RpcError

from node.platforms import DEFAULT_MIRROR
from npm.registry import DEFAULT_REGISTRY


def origin(value: object, default: str) -> str:
    text = str(value or "").strip().rstrip("/") or default
    try:
        url = urlsplit(text)
        if (
            url.scheme in ("http", "https")
            and url.hostname
            and not (url.username or url.password or url.query or url.fragment)
            and not any(c.isspace() for c in text)
        ):
            return text
    except ValueError:
        pass
    raise RpcError(INVALID_PARAMS, "Use an HTTP(S) mirror URL without credentials, query or fragment.")


@dataclass(frozen=True)
class Settings:
    registry: str
    mirror: str
    isolate: bool

    @classmethod
    def from_values(cls, values: dict[str, Any]) -> "Settings":
        return cls(
            origin(values.get("npmRegistry"), DEFAULT_REGISTRY),
            origin(values.get("nodeMirror"), DEFAULT_MIRROR),
            values.get("useInstanceHome", True) is not False,
        )
