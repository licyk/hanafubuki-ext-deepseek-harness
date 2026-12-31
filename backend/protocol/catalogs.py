"""Connect the provider, management and install wizard to the same upstream sources."""

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any

from hanafubuki_sdk import HostClient as Host

from configuration.settings import Settings
from node.index import Entry, releases
from node.platforms import DEFAULT_MIRROR, ReleaseError, Target
from node.release import NodeRelease, archive, shasums_url, with_digest
from node.selector import resolve
from npm.registry import DEFAULT_REGISTRY, decode
from npm.releases import Catalog
from protocol.errors import REQUEST_FAILED, RpcError
from shared.remote import Remote


@dataclass
class Sources:
    host: Host
    remote: Remote
    settings: Settings

    def packages(self, *, refresh: bool = False, cached: bool = False) -> Catalog | None:
        try:
            registry = self.settings.registry
        except RpcError:
            if cached:
                return None
            raise
        url = registry + "/@deepseek-ai%2Fdsh"
        if cached:
            try:
                data = json.loads(self.remote.path("registry", url).read_text(encoding="utf-8"))
            except (ValueError, OSError):
                return None
        else:
            data = self._document("registry", url, 600, refresh, registry != DEFAULT_REGISTRY)
        result = decode(data)
        if not result:
            if cached:
                return None
            raise RpcError(REQUEST_FAILED, "The npm registry returned no valid versions of @deepseek-ai/dsh.")
        return Catalog(result)

    def catalog(self, refresh: bool = False) -> Catalog:
        result = self.packages(refresh=refresh)
        assert result is not None
        return result

    def nodes(self, refresh: bool = False) -> list[Entry]:
        mirror = self.settings.mirror
        index = releases(self._document("index", mirror + "/index.json", 3600, refresh, mirror != DEFAULT_MIRROR))
        if not index:
            raise RpcError(REQUEST_FAILED, "The Node.js mirror returned an invalid or empty version index.")
        return index

    def runtime(self, requested: str, target: Target, engine: str | None) -> NodeRelease:
        mirror = self.settings.mirror
        selected = resolve(self.nodes(), requested, target, engine, mirror)
        release = archive(selected, target, mirror)
        url = shasums_url(release)
        digest = self.remote.read(self.host, "checksum", url, None, custom=mirror != DEFAULT_MIRROR)
        try:
            return with_digest(release, digest)
        except ReleaseError:
            self.remote.path("checksum", url).unlink(missing_ok=True)
            raise

    def _document(self, kind: str, url: str, ttl: int, refresh: bool, custom: bool) -> Any:
        return self.remote.read(self.host, kind, url, ttl, refresh=refresh, custom=custom)
