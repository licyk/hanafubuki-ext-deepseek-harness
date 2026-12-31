"""Source-specific caches with direct HTTP respecting host proxy preferences."""

from __future__ import annotations

import hashlib
import json
import threading
import time
import urllib.request
from pathlib import Path
from typing import Any, Protocol
from urllib.parse import urlsplit

from protocol.errors import REQUEST_FAILED, RpcError

MAX_BYTES = 32 * 1024 * 1024


class HostCalls(Protocol):
    def call(self, method: str, params: Any = None) -> Any: ...
    def host_info(self) -> dict: ...


def download(host: HostCalls, url: str, path: Path) -> None:
    mode = host.host_info().get("preferences", {}).get("network", {}).get("proxyMode", "system")
    if mode == "disabled":
        proxy = urllib.request.ProxyHandler({})
    elif mode == "manual":
        settings = host.call("host.settings.get")
        address = settings.get("proxyAddress") or settings.get("proxy_address")
        if not address:
            raise OSError("Manual proxy is unavailable")
        if "://" not in address:
            address = "http://" + address
        if urlsplit(address).scheme not in {"http", "https"}:
            raise OSError("Unsupported manual proxy")
        proxy = urllib.request.ProxyHandler({"http": address, "https": address})
    else:
        proxy = urllib.request.ProxyHandler()
    opener = urllib.request.build_opener(proxy)
    try:
        with opener.open(url, timeout=30) as response:
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise OSError("Catalogue response too large")
        path.write_bytes(data)
    except (OSError, ValueError) as error:
        # Never echo the user's proxy URL or its credentials.
        raise OSError("Catalogue download failed") from error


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
                download(host, url, partial)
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
                raise RpcError(REQUEST_FAILED, f"Cannot load {source}") from error
            finally:
                partial.unlink(missing_ok=True)
