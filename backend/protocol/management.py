"""Read-only instance projections and the exclusive configuration import plan."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from configuration import home
from instances import layout, plans, spec
from node.platforms import Target
from node.probe import node_version, npm_version
from npm.installed import installed
from npm.releases import Catalog
from npm.semver import parse
from protocol import choices
from protocol.context import TYPE_ID, Context, components
from protocol.errors import INVALID_PARAMS, REQUEST_FAILED, RpcError
from shared.locale import locale_strings


def status(ctx: Context, found: dict[str, Any]) -> dict[str, Any]:
    parts = components(found)
    shape = ctx.layout(found["type"], parts)
    program = shape.path(shape.node, parts)
    marker = plans.read_marker(parts.core.path) if not shape.global_prefix else None
    values = found.get("values") or {
        "nodeVersion": marker.node_version if marker else "",
        "version": marker.version if marker else "",
    }
    root = Path(found["path"])
    package = installed(shape.path(shape.dsh_prefix, parts) / layout.PACKAGE_JSON)
    isolated = not shape.global_prefix and ctx.sources.settings.isolate
    source = "prefix" if shape.global_prefix else "own" if parts.node.external else "managed"
    try:
        registry = ctx.sources.settings.registry
    except RpcError:
        # Invalid mirror settings must not hide the local paths.
        registry = None
    pin = spec.selected(values, "version")
    return {
        "instanceId": found["id"],
        "running": bool(found.get("running")),
        "identity": found.get("identity"),
        "revision": found.get("revision"),
        "locale": ctx.locale,
        "values": values,
        "installed": package.version.text if package else None,
        "engine": package.engine if package else None,
        "preview": bool(package and package.version.preview),
        "node": node_version(program),
        "nodePath": str(program),
        "npm": npm_version(program, shape.path(shape.npm, parts)),
        "nodeSource": source,
        "nodeVersion": spec.selected(values, "nodeVersion") if source == "managed" else None,
        "recordedNode": marker.node if marker else None,
        "core": str(parts.core.path),
        "registry": registry,
        "prefix": str(parts.core.path) if shape.global_prefix else None,
        "homePath": str(root / home.DSH_HOME) if isolated else None,
        "agentsPath": str(root / home.AGENTS_HOME) if not shape.global_prefix else None,
        "canCopyHome": isolated
        and found.get("lifecycle") == "ready"
        and not found.get("running")
        and bool(home.copies(root)),
        "requested": pin if not pin or parse(pin) else None,
        "legacySelector": bool(pin and not parse(pin)),
    }


def report(ctx: Context, data: Catalog, current: str | None) -> dict[str, Any]:
    previews = ctx.sources.settings.previews
    latest = data.latest(previews)
    return {
        "current": current,
        "latest": latest.version.text if latest else None,
        "hasUpdate": data.newer(current, previews),
        "notes": ctx.message("noStable") if not latest else None,
    }


def check(ctx: Context, found: dict[str, Any]) -> dict[str, Any]:
    parts = components(found)
    ctx.layout(TYPE_ID, parts)
    package = installed(parts.core.path / layout.PACKAGE_JSON)
    if not package:
        raise RpcError(REQUEST_FAILED, ctx.message("notInstalled"))
    return report(ctx, ctx.sources.catalog(), package.version.text)


def query(ctx: Context, frame: str, method: str, instance_id: str, refresh: bool) -> dict[str, Any]:
    if frame not in ("overview", "versions", "node", "configuration"):
        raise RpcError(INVALID_PARAMS, f"Unknown frame {frame}")
    if method not in ("status", "versions", "nodes", "checkUpdate"):
        raise RpcError(INVALID_PARAMS, f"Unknown method {method}")
    found = ctx.instance(instance_id)
    if method == "status":
        # Freshness is the host's snapshot concern (`frame.read`); the read
        # itself probes the runtime and stays truthful for a poll.
        return status(ctx, found)
    parts = components(found)
    shape = ctx.layout(found["type"], parts)
    package = installed(shape.path(shape.dsh_prefix, parts) / layout.PACKAGE_JSON)
    if method == "nodes":
        target = Target.current(ctx.platform)
        available = ctx.sources.nodes(refresh)
        return {
            "platform": target.key,
            "mirror": ctx.sources.settings.mirror,
            "rows": choices.runtimes(ctx, available, target, package.engine if package else None),
        }
    data = ctx.sources.catalog(refresh)
    result = report(ctx, data, package.version.text if package else None)
    if method == "versions":
        actual = node_version(shape.path(shape.node, parts))
        result.update({"registry": ctx.sources.settings.registry, "rows": choices.packages(ctx, data.releases, actual)})
    return result


def copy_plan(ctx: Context, instance_id: str) -> dict[str, Any]:
    found = ctx.instance(instance_id)
    ctx.layout(found["type"], components(found))
    if found["type"] != TYPE_ID or not ctx.sources.settings.isolate:
        raise RpcError(REQUEST_FAILED, ctx.message("copyGlobal"))
    if found.get("running"):
        raise RpcError(REQUEST_FAILED, ctx.message("copyRunning"))
    if not home.copies(Path(found["path"])):
        raise RpcError(REQUEST_FAILED, ctx.message("copyNothing"))
    return {
        "steps": [
            {
                "kind": "run",
                "command": ["{host.python}", "{extension.root}/backend/configuration/home.py", "{instance.root}"],
                "cwd": "{component.core}",
            }
        ],
        "notice": ctx.message("copyResult"),
    }


def overview(ctx: Context, instance_id: str) -> dict[str, Any]:
    found = ctx.instance(instance_id)
    parts = components(found)
    shape = ctx.layout(found["type"], parts)
    pkg = installed(shape.path(shape.dsh_prefix, parts) / layout.PACKAGE_JSON)
    node = node_version(shape.path(shape.node, parts))
    strings = locale_strings(ctx.locale)["frame"]
    source = "prefix" if shape.global_prefix else "own" if parts.node.external else "managed"
    rows = [
        {"label": "dsh", "value": pkg.version.text if pkg else strings["missing"]},
        {"label": "Node.js", "value": node or strings["unknown"]},
        {"label": strings["source"], "value": strings[source]},
    ]
    cached = ctx.sources.packages(cached=True)
    if cached:
        rows.append(
            {
                "label": strings["latest"],
                "value": cached.stable.version.text if cached.stable else strings["noStableShort"],
            }
        )
    return {"rows": rows}
