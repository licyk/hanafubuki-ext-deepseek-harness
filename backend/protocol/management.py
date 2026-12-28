"""Read-only instance projections and the exclusive configuration import plan."""

from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from hanafubuki_extension import INVALID_PARAMS, REQUEST_FAILED, RpcError

from configuration import home
from instances import layout, plans, spec
from node.platforms import Target
from node.probe import node_version, npm_version
from npm.installed import installed
from npm.releases import Catalog
from npm.semver import parse
from protocol import choices
from protocol.context import TYPE_ID, Context, components
from shared.locale import locale_strings

# A section's frame remounts on every switch and reads the status again, and
# the read probes the runtime and npm in child processes. A short cache keeps
# the switches snappy while a task's follow-up polls read through it. The key
# carries the settings the status reports, so a changed setting reads fresh.
STATUS_TTL = 30.0
_status_cache: dict[tuple[str, tuple[bool, str | None]], tuple[float, dict[str, Any]]] = {}


def status(ctx: Context, found: dict[str, Any]) -> dict[str, Any]:
    parts = components(found)
    shape = ctx.layout(found["type"], parts)
    program = shape.path(shape.node, parts)
    marker = plans.read_marker(parts.core.path) if not shape.global_prefix else None
    try:
        values = ctx.host.instance_configuration(found["id"]).get("values", {})
    except RpcError:
        values = {"nodeVersion": marker.node_version if marker else "", "version": marker.version if marker else ""}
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
        "canCopyHome": isolated and not found.get("running") and bool(home.copies(root)),
        "requested": pin if not pin or parse(pin) else None,
        "legacySelector": bool(pin and not parse(pin)),
        "locale": ctx.locale,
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
        try:
            settings = (ctx.sources.settings.isolate, ctx.sources.settings.registry)
        except RpcError:
            settings = (True, None)
        key = (instance_id, settings)
        cached = _status_cache.get(key)
        if cached and not refresh and time.monotonic() - cached[0] < STATUS_TTL:
            return cached[1]
        answer = status(ctx, found)
        _status_cache[key] = (time.monotonic(), answer)
        return answer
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
