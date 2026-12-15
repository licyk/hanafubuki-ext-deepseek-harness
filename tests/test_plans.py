"""The install parameters, the Node.js release choice and the plans the backend answers."""

from __future__ import annotations

import json
import shutil
import tempfile
import unittest
from pathlib import Path

from instances import layout, plans, spec
from node import release as node_release
from node.index import releases
from node.platforms import Target
from tests.support import FIXTURES

INDEX = json.loads((FIXTURES / "node-index.json").read_text(encoding="utf-8"))
SHASUMS = (FIXTURES / "node-v24.11.0-SHASUMS256.txt").read_text(encoding="utf-8")


class ValuesTest(unittest.TestCase):
    def test_accepted_values(self) -> None:
        for version in ("latest", "next", "alpha", "0.2.2", "0.2.2-rc.1", None, ""):
            for node in ("24", "v24", "26", "lts", "LTS", "latest", "24.9.0", "24.11.0", None, " 24 "):
                with self.subTest(version=version, node=node):
                    self.assertEqual(spec.issues({"version": version, "nodeVersion": node}), {})

    def test_refused_values(self) -> None:
        cases = {
            ("-g", "24"): {"version": "version"},
            ("{param.x}", "24"): {"version": "version"},
            ("latest", "22"): {"nodeVersion": "nodeTooOld"},
            ("latest", "24.8.9"): {"nodeVersion": "nodeTooOld"},
            ("latest", "24.x"): {"nodeVersion": "nodeVersion"},
            ("latest", "current"): {"nodeVersion": "nodeVersion"},
        }
        for (version, node), expected in cases.items():
            with self.subTest(version=version, node=node):
                self.assertEqual(spec.issues({"version": version, "nodeVersion": node}), expected)

    def test_versions_sort_by_precedence(self) -> None:
        versions = ["0.2.2-rc.1", "0.2.10", "0.2.2", "0.2.2-alpha.3", "0.2.2-rc.10", "0.2.2-rc.2"]
        self.assertEqual(
            sorted(versions, key=spec.version_key),
            ["0.2.2-alpha.3", "0.2.2-rc.1", "0.2.2-rc.2", "0.2.2-rc.10", "0.2.2", "0.2.10"],
        )


LINUX = layout.own("linux")


def components(core: Path, node: Path, core_external: bool = False, node_external: bool = False) -> layout.Components:
    return layout.Components(layout.Component(core, core_external), layout.Component(node, node_external))


class PlanTest(unittest.TestCase):
    release = node_release.with_digest(
        node_release.archive(
            next(x for x in releases(INDEX) if x.version.text == "24.11.0"), Target.for_platform("linux", "x64")
        ),
        SHASUMS,
    )

    def test_install_downloads_node_replacing_it_then_runs_npm(self) -> None:
        steps = plans.install_steps(LINUX, {"version": "next", "nodeVersion": "24.11.0"}, self.release, "24.11.0")
        self.assertEqual([step["kind"] for step in steps], ["download", "write-file", "run", "write-file"])
        self.assertEqual(
            steps[0],
            {
                "kind": "download",
                "url": self.release.url,
                "sha256": "46da9a098973ab7ba4fca76945581ecb2eaf468de347173897044382f10e0a0a",
                "unpackTo": "{component.node}",
                "strip": 1,
                "replace": True,
            },
        )
        self.assertEqual(steps[1]["path"], "{component.core}/.npmrc")
        self.assertEqual(
            steps[2]["command"],
            [
                "{component.node}/bin/node",
                "{component.node}/lib/node_modules/npm/bin/npm-cli.js",
                "install",
                "--prefix",
                "{component.core}",
                "--no-fund",
                "--no-audit",
                "@deepseek-ai/dsh@next",
            ],
        )
        self.assertEqual(steps[2]["cwd"], "{component.node}")
        # The registry is the instance's .npmrc, which the type's environment names.
        self.assertEqual(steps[2]["env"], {})
        self.assertEqual(steps[3]["path"], "{component.core}/hanafubuki-install.txt")
        self.assertEqual(steps[3]["content"], "version=next\nnodeVersion=24.11.0\nnode=24.11.0\n")

    def test_windows_runs_npm_from_node_root(self) -> None:
        steps = plans.install_steps(layout.own("windows"), {}, self.release, "24.11.0")
        self.assertEqual(
            steps[2]["command"][:2], ["{component.node}/node.exe", "{component.node}/node_modules/npm/bin/npm-cli.js"]
        )
        self.assertEqual(steps[2]["command"][-1], "@deepseek-ai/dsh@latest")

    def test_a_plan_keeps_node_only_for_the_release_it_resolves_to(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            node = Path(directory) / "node"
            (node / "bin").mkdir(parents=True)
            (node / "bin" / "node").write_text("")
            marker = plans.Marker("latest", "24", "24.11.0")
            program = LINUX.path(LINUX.node, components(Path(directory) / "core", node))
            self.assertTrue(plans.keeps_node(marker, "24.11.0", program, []))
            # `24` now resolves to a newer 24.x: the update downloads it.
            self.assertFalse(plans.keeps_node(marker, "24.22.3", program, []))
            self.assertFalse(plans.keeps_node(None, "24.11.0", program, []))
            self.assertFalse(plans.keeps_node(marker, "24.11.0", node / "node.exe", []))
            # A reinstall the user asked to rebuild `node` empties it first.
            self.assertFalse(plans.keeps_node(marker, "24.11.0", program, ["node"]))

        kept = plans.install_steps(LINUX, {"version": "0.2.2"}, None, "24.11.0")
        self.assertEqual([step["kind"] for step in kept], ["write-file", "run", "write-file"])
        self.assertIn("node=24.11.0\n", kept[2]["content"])

    def test_npmrc_holds_the_registry_and_text_the_backend_did_not_write_stays_literal(self) -> None:
        steps = plans.install_steps(LINUX, {}, self.release, "24.11.0", registry="https://mirror.example/{x}")
        self.assertTrue(steps[1]["content"].endswith("\nregistry=https://mirror.example/{{x}}\n"))
        plain = plans.install_steps(LINUX, {}, self.release, "24.11.0")[1]["content"]
        self.assertNotIn("registry=", plain)
        self.assertTrue(plain.startswith("# "))

    def test_marker_reads_back(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            core = Path(directory)
            self.assertIsNone(plans.read_marker(core))
            (core / plans.MARKER).write_text(plans.Marker("next", "lts", "26.13.1").text())
            self.assertEqual(plans.read_marker(core), plans.Marker("next", "lts", "26.13.1"))

    def test_launch_command(self) -> None:
        cases = (
            (layout.own("linux"), "{component.core}", "{component.node}/bin/node"),
            (layout.own("windows"), "{component.core}", "{component.node}/node.exe"),
            (layout.global_prefix("linux"), "{component.core}/lib", "{component.core}/bin/node"),
            (layout.global_prefix("windows"), "{component.core}", "{component.core}/node.exe"),
        )
        for kind, core, node in cases:
            command = plans.launch_command(kind)
            self.assertEqual(
                command["argv"],
                [
                    "{host.python}",
                    "{extension.root}/launcher/launch.py",
                    "--core",
                    core,
                    "--node",
                    node,
                    "--port",
                    "{port}",
                ],
            )

    def test_launch_sets_no_variable_of_its_own(self) -> None:
        # dsh's homes and npm's configuration are each type's environment.
        self.assertEqual(plans.launch_command(LINUX)["env"], {})
        self.assertEqual(plans.launch_command(layout.global_prefix("linux"))["env"], {})

    def test_a_global_prefix_runs_its_own_npm_globally_and_nothing_else(self) -> None:
        for platform, node, npm in (
            ("linux", "{component.core}/bin/node", "{component.core}/lib/node_modules/npm/bin/npm-cli.js"),
            ("windows", "{component.core}/node.exe", "{component.core}/node_modules/npm/bin/npm-cli.js"),
        ):
            [step] = plans.global_install_steps(layout.global_prefix(platform), {"version": "0.2.2"})
            self.assertEqual(
                step["command"],
                [
                    node,
                    npm,
                    "install",
                    "--global",
                    "--prefix",
                    "{component.core}",
                    "--no-fund",
                    "--no-audit",
                    "@deepseek-ai/dsh@0.2.2",
                ],
            )
            self.assertEqual(step["cwd"], "{component.core}")
            # Nothing is written in the user's prefix, and npm reads the user's configuration.
            self.assertEqual(step["env"], {})


class LayoutTest(unittest.TestCase):
    def setUp(self) -> None:
        self.root = Path(tempfile.mkdtemp())

    def tearDown(self) -> None:
        shutil.rmtree(self.root, ignore_errors=True)

    def touch(self, *paths: str) -> None:
        for path in paths:
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text("")

    def test_each_type_has_its_layout(self) -> None:
        for platform in ("linux", "windows", "macos"):
            self.assertEqual(layout.for_type("dsh", platform), layout.own(platform))
            self.assertEqual(layout.for_type("dsh-global", platform), layout.global_prefix(platform))

    def test_a_unix_global_prefix(self) -> None:
        parts = components(self.root, self.root / "bin", True, True)
        found = layout.global_prefix("linux")
        self.assertEqual(found.path(found.node, parts), self.root / "bin" / "node")
        self.assertEqual(found.path(found.dsh_prefix, parts), self.root / "lib")

    def test_a_windows_global_prefix(self) -> None:
        parts = components(self.root, self.root / "node_modules" / "npm", True, True)
        found = layout.global_prefix("windows")
        self.assertEqual(found.path(found.node, parts), self.root / "node.exe")
        self.assertEqual(found.path(found.npm, parts), self.root / "node_modules/npm/bin/npm-cli.js")

    def test_a_core_holding_node_is_a_prefix_attached_by_an_earlier_version(self) -> None:
        own = components(self.root / "core", self.root / "node")
        self.touch("node/bin/node", "node/node.exe", "core/node_modules/@deepseek-ai/dsh/package.json")
        self.assertFalse(layout.holds_node_program(own, "linux"))
        self.assertFalse(layout.holds_node_program(own, "windows"))
        legacy = components(self.root, self.root / "bin")
        self.touch("bin/node")
        self.assertTrue(layout.holds_node_program(legacy, "linux"))
        self.assertFalse(layout.holds_node_program(legacy, "windows"))
        self.touch("node.exe")
        self.assertTrue(layout.holds_node_program(legacy, "windows"))

    def test_the_components_the_host_sends(self) -> None:
        elsewhere = self.root / "elsewhere"
        sent = {
            "id": "dsh-1",
            "components": {
                "core": {"path": str(self.root / "core"), "external": False},
                "node": {"path": str(elsewhere), "external": True},
                "unknown": {"path": "x"},
            },
        }
        parts = layout.components(sent)
        self.assertEqual(parts, components(self.root / "core", elsewhere, False, True))
        assert parts is not None
        # The user's Node.js in `node` is still the own layout: its program is `<node>/bin/node`.
        found = layout.own("linux")
        self.assertEqual(found.path(found.node, parts), elsewhere / "bin" / "node")
        self.assertIsNone(layout.components({"id": "dsh-1"}))
        self.assertIsNone(layout.components({"components": {"core": {"path": "a"}}}))


if __name__ == "__main__":
    unittest.main()
