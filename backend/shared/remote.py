"""Small source-specific caches. Only a user-selected, unlisted mirror uses system networking."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import tomllib
import urllib.request
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from hanafubuki_extension import REQUEST_FAILED, RpcError

with (Path(__file__).resolve().parents[2] / "hanafubuki-extension.toml").open("rb") as manifest:
    HOST_NETWORK = frozenset(tomllib.load(manifest)["permissions"]["network"])


class HostCalls(Protocol):
    def call(self, method: str, params: Any = None) -> Any: ...


class Remote:
    def __init__(self, data_dir: Path) -> None:
        self.cache = data_dir / "cache"
        self.locks = {source: threading.Lock() for source in ("registry", "index", "checksum")}

    def path(self, source: str, url: str) -> Path:
        return self.cache / f"{source}-{hashlib.sha256(url.encode()).hexdigest()[:24]}"

    def read(
        self,
        host: HostCalls,
        source: str,
        url: str,
        max_age: float | None,
        *,
        refresh: bool = False,
        custom: bool = False,
    ) -> Any:
        def decode(file: Path) -> Any:
            text = file.read_text(encoding="utf-8")
            return text if source == "checksum" else json.loads(text)

        path = self.path(source, url)
        with self.locks[source]:
            if not refresh and path.is_file() and (max_age is None or time.time() - path.stat().st_mtime < max_age):
                try:
                    return decode(path)
                except (ValueError, OSError):
                    pass
            partial = path.with_suffix(".part")
            try:
                self.cache.mkdir(parents=True, exist_ok=True)
                if custom and urlsplit(url).hostname not in HOST_NETWORK:
                    with urllib.request.urlopen(url, timeout=15) as response:
                        partial.write_bytes(response.read())
                else:
                    host.call("download.fetch", {"url": url, "destination": str(partial)})
                value = decode(partial)
                partial.replace(path)
                return value
            except (RpcError, OSError, ValueError) as error:
                if not refresh and path.is_file():
                    try:
                        return decode(path)
                    except (ValueError, OSError):
                        pass
                if isinstance(error, RpcError):
                    raise
                raise RpcError(REQUEST_FAILED, f"Cannot load {source}: {error}") from error
            finally:
                partial.unlink(missing_ok=True)
