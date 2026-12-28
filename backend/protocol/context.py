"""The declarations and host state visible to one provider request."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from hanafubuki_extension import INVALID_PARAMS, REQUEST_FAILED, Host, RpcError

from configuration.settings import Settings
from instances import layout
from instances.layout import Components, Layout
from protocol.catalogs import Sources
from shared.locale import locale_strings
from shared.remote import Remote

TYPE_ID = "io.github.licyk.deepseek-harness:dsh"
GLOBAL_TYPE_ID = TYPE_ID + "-global"


@dataclass(frozen=True)
class Context:
    host: Host
    platform: str
    locale: str
    sources: Sources

    @classmethod
    def read(cls, host: Host, remote: Remote) -> Context:
        info = host.call("host.info")
        settings = Settings(host.call("settings.get").get("values", {}))
        return cls(host, info["platform"], info.get("locale", "en"), Sources(host, remote, settings))

    def message(self, key: str, **values: Any) -> str:
        return str(locale_strings(self.locale)["notices"][key]).format(**values)

    def instance(self, instance_id: str) -> dict[str, Any]:
        for instance in self.host.call("instances.ofType", {}).get("instances", []):
            if instance.get("id") == instance_id and instance.get("type") in (TYPE_ID, GLOBAL_TYPE_ID):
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
        """The extension's directory of the host's shared cache, for npm's cache."""
        return str(self.host.call("cache.path")["path"])


def components(instance: dict[str, Any]) -> Components:
    parts = layout.components(instance)
    if not parts:
        raise RpcError(INVALID_PARAMS, "Missing instance components")
    return parts
