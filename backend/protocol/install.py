"""Validate offline and pin both targets before Hanafubuki starts exclusive maintenance."""

from __future__ import annotations

from typing import Any

from instances import layout, plans, spec
from node.platforms import ReleaseError, Target
from node.probe import node_version
from npm.installed import installed
from npm.registry import Release
from npm.releases import SelectionError
from npm.semver import parse, satisfies
from protocol.context import TYPE_ID, Context, components
from protocol.errors import REQUEST_FAILED, RpcError
from shared.locale import locale_strings


def validate(ctx: Context, type_id: str, values: dict[str, Any], instance: dict[str, Any] | None) -> dict[str, str]:
    texts = locale_strings(ctx.locale)["issues"]
    result = {name: texts[key] for name, key in spec.issues(values).items()}
    if type_id != TYPE_ID or result:
        return result
    # The wizard already fetched the catalogue. Discovery and offline reads do not wait on it.
    data = ctx.sources.packages(cached=True)
    selection = spec.selected(values, "version")
    selected = data.find(selection) if selection and data else data.stable if data else None
    if selected and not selected.usable:
        result["version"] = ctx.message("invalidRange", value=selected.engine)
    parts = layout.components(instance)
    if parts and parts.node.external:
        shape = ctx.layout(type_id, parts)
        try:
            check_runtime(ctx, shape, parts, selected)
        except RpcError as error:
            result["nodeVersion"] = error.message
    elif selected:
        requested = parse(spec.selected(values, "nodeVersion").removeprefix("v"))
        if requested and not satisfies(requested, selected.engine):
            result["nodeVersion"] = ctx.message("engineMismatch", version=requested.text, engine=selected.engine)
    return result


def check_runtime(ctx: Context, shape: layout.Layout, parts: layout.Components, package: Release | None) -> str:
    program = shape.path(shape.node, parts)
    npm = shape.path(shape.npm, parts)
    actual = parse(node_version(program))
    if not actual:
        raise RpcError(REQUEST_FAILED, ctx.message("nodeUnreadable", program=program))
    if not npm.is_file():
        raise RpcError(REQUEST_FAILED, ctx.message("npmMissing", npm=npm, program=program))
    if package and not satisfies(actual, package.engine):
        raise RpcError(REQUEST_FAILED, ctx.message("engineMismatch", version=actual.text, engine=package.engine))
    return actual.text


def plan(
    ctx: Context, type_id: str, kind: str, values: dict[str, Any], instance: dict[str, Any], recreate: list[str]
) -> list[dict[str, Any]]:
    parts = components(instance)
    shape = ctx.layout(type_id, parts)
    current = installed(shape.path(shape.dsh_prefix, parts) / layout.PACKAGE_JSON)
    wanted = spec.selected(values, "version")
    requested = spec.selected(values, "nodeVersion")
    try:
        package = ctx.sources.catalog().resolve(
            wanted,
            update=kind == "update",
            installed=current.version.text if current else None,
            previews=ctx.sources.settings.previews,
        )
    except SelectionError as error:
        raise RpcError(REQUEST_FAILED, ctx.message(error.key, value=error.value)) from error
    if shape.global_prefix:
        actual = check_runtime(ctx, shape, parts, package)
        return plans.global_install_steps(shape, package, actual)
    registry = ctx.sources.settings.registry
    cache = ctx.cache()
    program = shape.path(shape.node, parts)
    marker = plans.read_marker(parts.core.path)
    # Explicit native management switches carry the installed package and the
    # selected node policy, while ordinary updates retain the existing runtime.
    if (
        kind == "update"
        and current
        and not parts.node.external
        and "nodeVersion" in values
        and wanted == current.version.text
        and marker
        and requested != marker.node_version
    ):
        try:
            release = ctx.sources.runtime(requested, Target.current(ctx.platform), package.engine)
        except ReleaseError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from error
        updated = plans.Marker(current.version.text, requested, release.version)
        steps = plans.node_steps(None if node_version(program) == release.version else release)
        return [
            *steps,
            {
                "kind": "write-file",
                "path": "{component.core}/" + plans.MARKER,
                "content": plans.literal(updated.text()),
            },
        ]
    # A management switch names one change: the other key arrives as it is
    # stored, so only that one target's steps go into the plan.
    if kind == "reinstall" and not recreate and marker is not None:
        if marker.node_version == requested and wanted != marker.version:
            return switch_plan(ctx, "dsh", values, instance)
        if marker.version == wanted and requested != marker.node_version:
            return switch_plan(ctx, "node", values, instance)
    # Updating dsh or switching its release must not silently switch the runtime.
    keep = kind == "update" or (
        kind == "reinstall" and marker is not None and marker.node_version == requested and program.is_file()
    )
    if parts.node.external or ("node" not in recreate and keep):
        actual = check_runtime(ctx, shape, parts, package)
        return plans.install_steps(shape, values, package, None, actual, registry, cache)
    try:
        release = ctx.sources.runtime(requested, Target.current(ctx.platform), package.engine)
    except ReleaseError as error:
        raise RpcError(REQUEST_FAILED, str(error)) from error
    reuse = (
        "node" not in recreate and node_version(program) == release.version and shape.path(shape.npm, parts).is_file()
    )
    return plans.install_steps(shape, values, package, None if reuse else release, release.version, registry, cache)


def switch_plan(ctx: Context, target: str, values: dict[str, Any], instance: dict[str, Any]) -> list[dict[str, Any]]:
    """One target's plan for the management frames: only Node.js or only dsh moves.

    The host's reinstall confirmation starts this as an ordinary reinstall
    whose values name exactly one change, so neither flow rebuilds or
    re-resolves the other: switching dsh keeps the running runtime byte for
    byte, and switching the runtime keeps the pinned dsh release.

    Args:
        ctx: The callback context.
        target: ``"node"`` or ``"dsh"``.
        values: The frame's install values: ``version`` for dsh, ``nodeVersion``
            for the runtime; the other key arrives unchanged and is ignored.
        instance: The instance document.

    Returns:
        Step documents for the one target.
    """
    parts = components(instance)
    shape = ctx.layout(TYPE_ID, parts)
    marker = plans.read_marker(parts.core.path)
    registry = ctx.sources.settings.registry
    requested_node = spec.selected(values, "nodeVersion")
    actual_node = check_runtime(ctx, shape, parts, None)
    if target == "node":
        try:
            release = ctx.sources.runtime(requested_node, Target.current(ctx.platform), None)
        except ReleaseError as error:
            raise RpcError(REQUEST_FAILED, str(error)) from error
        return plans.node_steps(None if node_version(shape.path(shape.node, parts)) == release.version else release)
    installed = marker.version if marker else None
    package = ctx.sources.catalog().resolve(spec.selected(values, "version"), installed=installed)
    if shape.global_prefix:
        return plans.global_install_steps(shape, package, actual_node)
    return plans.dsh_steps(shape, values, package, actual_node, registry, ctx.cache())
