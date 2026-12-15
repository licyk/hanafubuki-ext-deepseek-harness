"""Kardia callbacks for two instance types. Planning and UI projections live in separate modules."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from hanafubuki_extension import INVALID_PARAMS, REQUEST_FAILED, Handler, Host, RpcError

from instances.plans import launch_command
from node.platforms import ReleaseError
from protocol import choices, install, management
from protocol.context import TYPE_ID, Context, components
from shared.remote import Remote


class Backend(Handler):
    def __init__(self) -> None:
        self.remote: Remote | None = None

    def context(self, host: Host) -> Context:
        if self.remote is None:
            self.remote = Remote(Path(os.environ.get("HANAFUBUKI_EXTENSION_DATA") or host.call("storage.path")["path"]))
        return Context.read(host, self.remote)

    def validate_spec(
        self, host: Host, type_id: str, values: dict[str, Any], instance: dict[str, Any] | None = None
    ) -> dict[str, str]:
        return install.validate(self.context(host), type_id, values, instance)

    def install_options(
        self,
        host: Host,
        type_id: str,
        source: str,
        values: dict[str, str],
        instance: dict[str, Any] | None,
        refresh: bool,
    ) -> list[dict[str, Any]]:
        try:
            return choices.options(self.context(host), type_id, source, values, refresh)
        except ReleaseError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from error

    def install_plan(
        self,
        host: Host,
        type_id: str,
        kind: str,
        values: dict[str, Any],
        instance: dict[str, Any],
        *,
        recreate_components: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        return install.plan(self.context(host), type_id, kind, values, instance, recreate_components or [])

    def launch_plan(
        self,
        host: Host,
        type_id: str,
        role: str,
        port: int,
        values: dict[str, Any],
        instance: dict[str, Any],
        *,
        launch_values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if role != "web":
            raise RpcError(INVALID_PARAMS, f"Unknown server role {role}")
        return launch_command(self.context(host).layout(type_id, components(instance)))

    def manage(
        self,
        host: Host,
        type_id: str,
        operation: str,
        instance: dict[str, Any],
        *,
        values: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if operation != "copy-user-home" or type_id != TYPE_ID:
            raise RpcError(INVALID_PARAMS, f"Unknown operation {operation}")
        return management.copy_plan(self.context(host), instance["id"])

    def check_update(
        self, host: Host, type_id: str, values: dict[str, Any], instance: dict[str, Any]
    ) -> dict[str, Any]:
        if type_id != TYPE_ID:
            raise RpcError(INVALID_PARAMS, f"No update check for {type_id}")
        return management.check(self.context(host), instance)

    def panel_query(self, host: Host, panel: str, block: str, context: dict[str, Any]) -> dict[str, Any]:
        if (panel, block) != ("overview", "runtime"):
            raise RpcError(INVALID_PARAMS, "Unknown overview block")
        return management.overview(self.context(host), context["instanceId"])

    def frame_call(self, host: Host, frame: str, method: str, params: Any, context: dict[str, Any]) -> Any:
        try:
            return management.query(
                self.context(host),
                frame,
                method,
                context.get("instanceId", ""),
                isinstance(params, dict) and params.get("refresh") is True,
            )
        except ReleaseError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from error
