"""The declarations and host state visible to one provider request."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from hanafubuki_sdk import HostClient as Host

from configuration.settings import Settings
from instances import layout
from instances.layout import Components, Layout
from protocol.catalogs import Sources
from protocol.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError
from shared.locale import locale_strings
from shared.remote import Remote

TYPE_ID = "io.github.licyk.deepseek-harness:dsh"
GLOBAL_TYPE_ID = TYPE_ID + "-global"
TYPES = (TYPE_ID, GLOBAL_TYPE_ID)


def project(snapshot: dict[str, Any]) -> dict[str, Any]:
    instance, install = snapshot.get("instance", {}), snapshot.get("install", {})
    return {
        "id": instance.get("id"),
        "type": install.get("type"),
        "path": snapshot.get("installDir") or instance.get("installDir"),
        "components": instance.get("componentPaths"),
        "running": False,
        "identity": install.get("instanceIdentity"),
        "revision": instance.get("configRevision"),
        "lifecycle": install.get("lifecycle", {}).get("state"),
        "values": install.get("spec", {}),
    }


@dataclass(frozen=True)
class Context:
    host: Host
    platform: str
    locale: str
    sources: Sources

    @classmethod
    def read(cls, host: Host, remote: Remote) -> Context:
        info = host.host_info()
        settings = Settings(host.get_settings())
        return cls(
            host, info["platform"], info.get("preferences", {}).get("locale", "en"), Sources(host, remote, settings)
        )

    def message(self, key: str, **values: Any) -> str:
        return str(locale_strings(self.locale)["notices"][key]).format(**values)

    def instance(self, instance_id: str) -> dict[str, Any]:
        try:
            instance = project(self.host.instances_get(instance_id))
        except (RuntimeError, ValueError, TypeError) as error:
            raise RpcError(REQUEST_FAILED, f"No DeepSeek Harness instance {instance_id}") from error
        if instance.get("id") == instance_id and instance.get("type") in TYPES:
            return instance
        raise RpcError(REQUEST_FAILED, f"No DeepSeek Harness instance {instance_id}")

    def layout(self, type_id: str, parts: Components) -> Layout:
        if type_id == GLOBAL_TYPE_ID:
            return layout.global_prefix(self.platform)
        if type_id != TYPE_ID:
            raise RpcError(INVALID_PARAMS, f"Unknown instance type {type_id}")
        if layout.holds_node_program(parts, self.platform):
            raise RpcError(REQUEST_FAILED, self.message("legacyGlobal", prefix=parts.core.path))
        return layout.own(self.platform)

    def cache(self) -> str:
        # v2 no longer exposes the v1 shared cache authority. Use the private
        # extension data directory, shared across its own instances only.
        cache = Path(self.host.data_dir) / "npm-cache"
        cache.mkdir(parents=True, exist_ok=True)
        return str(cache)


def components(instance: dict[str, Any]) -> Components:
    parts = layout.components(instance)
    if not parts:
        raise RpcError(INVALID_PARAMS, "Missing instance components")
    return parts
