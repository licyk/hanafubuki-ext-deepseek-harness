"""The steps and commands the backend plans for the host, as templates.

The host resolves the placeholders (``{component.node}``, ``{host.python}``,
``{extension.root}``, ``{port}``), gives each step and the server the
type's ``[environment]`` (for ``dsh``, npm's configuration and dsh's homes,
``types/dsh.toml``) and runs what is planned; text the backend did not
write itself has its braces doubled so it stays literal.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from instances.layout import Layout
from instances.spec import selected
from node.release import NodeRelease
from npm.registry import Release

# Written last by every install and update of the extension's own layout, so
# it names what is installed.
MARKER = "hanafubuki-install.txt"
NPMRC = ".npmrc"


@dataclass(frozen=True)
class Marker:
    """What an install recorded in ``core``: the values it used and the Node.js it got."""

    version: str
    node_version: str
    node: str

    def text(self) -> str:
        """The marker file's content."""
        return f"version={self.version}\nnodeVersion={self.node_version}\nnode={self.node}\n"


def read_marker(core: Path) -> Marker | None:
    """The marker an install wrote in ``core``; ``None`` when there is none."""
    try:
        lines = (core / MARKER).read_text(encoding="utf-8").splitlines()
    except (OSError, UnicodeError):
        return None
    fields = dict(line.split("=", 1) for line in lines if "=" in line)
    return Marker(fields.get("version", ""), fields.get("nodeVersion", ""), fields.get("node", ""))


def install_steps(
    layout: Layout,
    values: dict[str, object],
    package: Release,
    node: NodeRelease | None,
    node_text: str,
    registry: str = "",
    cache: str = "",
) -> list[dict[str, Any]]:
    """The own layout's plan: Node.js when ``node`` is given, the instance's npm configuration, npm, the marker.

    Args:
        layout: The instance's layout, the extension's own.
        values: The install parameters' values.
        node: The release to download, or ``None`` to keep the Node.js there
            (the instance's, or the user's own in an external ``node``).
        node_text: The Node.js version the instance has once the plan ran.
        registry: The npm registry, empty for npm's default.
        cache: The host's shared cache directory for npm, empty for the
            type's own instance cache.

    Returns:
        Step documents.
    """
    return [*node_steps(node), *dsh_steps(layout, values, package, node_text, registry, cache)]


def node_steps(node: NodeRelease | None) -> list[dict[str, Any]]:
    """The Node.js runtime's own steps: the download, replaced in whole."""
    if node is None:
        return []
    # `replace`: the new Node.js is unpacked beside the old one and swapped
    # in whole, so a failed download keeps the working one.
    return [
        {
            "kind": "download",
            "url": literal(node.url),
            "sha256": node.sha256,
            "unpackTo": "{component.node}",
            "strip": 1,
            "replace": True,
        }
    ]


def dsh_steps(
    layout: Layout,
    values: dict[str, object],
    package: Release,
    node_text: str,
    registry: str = "",
    cache: str = "",
) -> list[dict[str, Any]]:
    """The dsh release's own steps: the npm configuration, npm, the marker."""
    steps: list[dict[str, Any]] = []
    # The type's environment points npm's user configuration here, never at
    # the user's ~/.npmrc. Writing it creates `core` on a first install.
    steps.append({"kind": "write-file", "path": f"{{component.core}}/{NPMRC}", "content": literal(npmrc(registry))})
    steps.append(_npm_install(layout, package, cache))
    steps.append(_verify(layout, package, node_text))
    marker = Marker(package.version.text, selected(values, "nodeVersion"), node_text)
    steps.append({"kind": "write-file", "path": f"{{component.core}}/{MARKER}", "content": literal(marker.text())})
    return steps


def npmrc(registry: str) -> str:
    """The instance's npm user configuration: the registry setting, when there is one."""
    text = "# Written by Hanafubuki's DeepSeek Harness extension at each install and update.\n"
    return text + (f"registry={registry}\n" if registry else "")


def global_install_steps(layout: Layout, package: Release, node_text: str) -> list[dict[str, Any]]:
    return [_npm_install(layout, package), _verify(layout, package, node_text)]


def launch_command(layout: Layout) -> dict[str, Any]:
    """The ``web`` role's command: the launcher on the managed Python, which runs dsh."""
    return {
        "argv": [
            "{host.python}",
            "{extension.root}/launcher/launch.py",
            "--core",
            layout.dsh_prefix,
            "--node",
            layout.node,
            "--port",
            "{port}",
        ],
        "env": {},
    }


def literal(text: str) -> str:
    """``text`` as template text that resolves to itself."""
    return text.replace("{", "{{").replace("}", "}}")


def _npm_install(layout: Layout, package: Release, cache: str = "") -> dict[str, Any]:
    # Verbose: the host's step executor captures the output into the task,
    # so a stalled or failed install shows what npm was doing.
    command = [layout.node, layout.npm, "install", "--verbose"]
    if layout.global_prefix:
        command.append("--global")
    command.extend(["--prefix", "{component.core}", "--no-fund", "--no-audit", "--save-exact", package.specifier])
    step: dict[str, Any] = {
        "kind": "run",
        "command": command,
        "cwd": "{component.core}" if layout.global_prefix else "{component.node}",
    }
    if cache:
        # The host's shared cache, over the type's per-instance one, so the
        # tarballs of every instance come from the same place.
        step["env"] = {"npm_config_cache": literal(cache)}
    return step


def _verify(layout: Layout, package: Release, node_text: str) -> dict[str, Any]:
    return {
        "kind": "run",
        "command": [
            layout.node,
            "{extension.root}/launcher/verify.mjs",
            layout.npm,
            layout.dsh_prefix,
            package.version.text,
            node_text,
        ],
        "cwd": "{component.core}",
    }
