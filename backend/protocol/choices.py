"""Both entry points project the same ordered catalogues, including unavailable rows."""

from __future__ import annotations

from typing import Any

from hanafubuki_extension import INVALID_PARAMS, RpcError

from node.index import Entry
from node.platforms import Target
from node.selector import unavailable
from npm.registry import Release
from npm.semver import parse, satisfies
from protocol.context import TYPE_ID, Context


def packages(ctx: Context, items: list[Release], node: str | None) -> list[dict[str, Any]]:
    current = parse(node.removeprefix("v")) if node else None
    result = []
    for row in items:
        note = ""
        if not row.usable:
            note = ctx.message("invalidRange", value=row.engine)
        elif current and not satisfies(current, row.engine):
            note = ctx.message("engineMismatch", version=current.text, engine=row.engine)
        result.append(
            {
                "version": row.version.text,
                "preview": row.version.preview,
                "engine": row.engine,
                "date": row.date,
                "deprecated": row.deprecated,
                "disabled": note,
            }
        )
    return result


def runtimes(ctx: Context, items: list[Entry], target: Target, engine: str | None) -> list[dict[str, Any]]:
    labels = {
        "platform": ctx.message("noPlatform", platform=target.key),
        "npm": ctx.message("noNpm"),
        "engine": ctx.message("requiresNode", engine=engine),
        "": "",
    }
    return [
        {
            "version": row.version.text,
            "preview": row.version.preview,
            "date": row.date,
            "lts": row.lts,
            "npm": row.npm,
            "disabled": labels[unavailable(row, target, engine)],
        }
        for row in items
    ]


def options(ctx: Context, type_id: str, source: str, values: dict[str, str], refresh: bool) -> list[dict[str, Any]]:
    if source == "dshVersions":
        catalog = ctx.sources.catalog(refresh)
        # Leave dsh selectable even if a sibling selection would need a different Node.js.
        rows = packages(ctx, catalog.releases, None)
        # An empty value also arrives during discovery. Block the unavailable default
        # in the wizard and enforce it in the plan, without blocking attachment.
        stable = catalog.stable
        result = [
            {
                "value": "",
                "label": ctx.message("latestStable", value=stable.version.text) if stable else ctx.message("noStable"),
                "disabled": stable is None,
            }
        ]
        for package in rows:
            channel = ctx.message("preview" if package["preview"] else "stable")
            result.append(choice(package, channel, "Node.js " + package["engine"] if package["engine"] else ""))
        return result
    if source == "nodeVersions" and type_id == TYPE_ID:
        selected = values.get("version")
        data = ctx.sources.catalog() if selected else ctx.sources.packages(cached=True)
        row = data.find(selected) if data and selected else data.stable if data else None
        target = Target.current(ctx.platform)
        nodes = runtimes(ctx, ctx.sources.nodes(refresh), target, row.engine if row else None)
        return [
            choice(n, "LTS " + n["lts"] if n["lts"] else ctx.message("preview") if n["preview"] else "", target.key)
            for n in nodes
        ]
    raise RpcError(INVALID_PARAMS, f"Unknown install catalogue {source}")


def choice(row: dict[str, Any], channel: str, detail: str) -> dict[str, Any]:
    label = " · ".join(filter(None, [row["version"], channel, row["disabled"] or detail]))
    return {"value": row["version"], "label": label, "disabled": bool(row["disabled"])}
