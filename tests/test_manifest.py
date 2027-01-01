"""The package as the host reads it: the manifest, what it contributes, its strings, its frame and its archive."""

from __future__ import annotations

import hashlib
import json
import re
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from typing import Any

from instances import layout
from tests.support import ROOT

sys.path.insert(0, str(ROOT / "scripts"))
import package

EXTENSION_ID = "io.github.licyk.deepseek-harness"
KEY = re.compile(r"ext\.io\.github\.licyk\.deepseek-harness\.([A-Za-z0-9_.-]+)")


def manifest() -> dict[str, Any]:
    return json.loads((ROOT / "extension.json").read_text(encoding="utf-8"))


def descriptor(name: str = "dsh") -> dict[str, Any]:
    return json.loads((ROOT / "types" / f"{name}.json").read_text(encoding="utf-8"))


def flatten(strings: dict[str, Any], prefix: str = "") -> dict[str, str]:
    flat: dict[str, str] = {}
    for name, value in strings.items():
        if isinstance(value, dict):
            flat.update(flatten(value, f"{prefix}{name}."))
        else:
            flat[f"{prefix}{name}"] = value
    return flat


def locale(name: str) -> dict[str, str]:
    return flatten(json.loads((ROOT / "locales" / f"{name}.json").read_text(encoding="utf-8")))


class ManifestTest(unittest.TestCase):
    def test_manifest(self) -> None:
        document = manifest()
        self.assertEqual(document["id"], EXTENSION_ID)
        self.assertEqual(document["engines"], {"hanafubuki": ">=0.5.3"})
        self.assertEqual(
            document["update"],
            {"url": "https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/latest/download/latest.json"},
        )
        self.assertEqual(
            document["backend"],
            {
                "runtime": "python",
                "entry": "backend/main.py",
                "requirements": "requirements.txt",
                "sdWebuiAllInOne": True,
            },
        )
        self.assertTrue((ROOT / document["backend"]["entry"]).is_file())
        schema = json.loads(
            (ROOT / "web/node_modules/@hanafubuki/extension-sdk/schemas/extension.schema.json").read_text(
                encoding="utf-8"
            )
        )
        import jsonschema

        jsonschema.validate(document, schema)

    def test_every_contributed_path_exists(self) -> None:
        for path in (
            "dist/index.js",
            "dist/style.css",
            "types/dsh.json",
            "types/dsh-global.json",
            "locales/en.json",
            "locales/zh.json",
            "images/preview.png",
            "launcher/launch.py",
            "launcher/start-dsh.mjs",
            "launcher/intercept.mjs",
            "launcher/open-stub.mjs",
        ):
            self.assertTrue((ROOT / path).is_file(), path)

    def test_type(self) -> None:
        document = descriptor()
        self.assertEqual((document["name"], document["provider"]), ("dsh", "backend"))
        self.assertEqual(document["defaultName"], "DeepSeek Harness")
        self.assertEqual(descriptor("dsh-global")["defaultName"], "DeepSeek Harness (global npm install)")
        core, node = document["components"]
        self.assertEqual(core["name"], "core")
        self.assertNotIn("external", core)
        self.assertEqual((node["name"], node["external"]), ("node", "allowed"))
        # The program the Paths panel picks: Node's own layout, as the backend's plans address it.
        self.assertEqual(node["executable"], {"unix": "bin/node", "windows": "node.exe"})
        for platform in ("linux", "windows"):
            own = layout.own(platform)
            program = node["executable"]["windows" if platform == "windows" else "unix"]
            self.assertEqual(own.node, f"{{component.node}}/{program}")
        self.assertEqual(document["runtime"], {"kind": "none"})
        self.assertEqual(document["management"]["operations"], ["update", "terminal", "update-check"])
        self.assertNotIn("steps", document.get("install", {}))
        self.assert_web_server(document)
        defaults = {parameter["name"]: parameter["default"] for parameter in document["install"]["parameters"]}
        self.assertEqual(defaults, {"version": "", "nodeVersion": ""})
        version, node = document["install"]["parameters"]
        self.assertNotIn("clearOnUpdate", version)
        self.assertEqual(version["optionsSource"], "dshVersions")
        self.assertEqual(node["optionsSource"], "nodeVersions")
        self.assertEqual([o["value"] for o in node["options"]], ["", "lts", "latest"])
        self.assertFalse(node.get("advanced"))
        [own] = document["discovery"]
        self.assertEqual(own["markers"], ["core/node_modules/@deepseek-ai/dsh/package.json", "node"])
        self.assertNotIn("components", own)
        self.assertNotIn("external", own)

    def test_global_type(self) -> None:
        document = descriptor("dsh-global")
        self.assertEqual((document["name"], document["provider"]), ("dsh-global", "backend"))
        # Only discovery attaches one: the host never creates or imports it.
        self.assertIs(document["attachOnly"], True)
        self.assertNotIn("attachOnly", descriptor("dsh"))
        core, node = document["components"]
        self.assertEqual((core["name"], core["external"]), ("core", "allowed"))
        self.assertEqual((node["name"], node["external"]), ("node", "allowed"))
        # Its `node` is a folder inside the prefix, which holds no `bin/node`.
        self.assertNotIn("executable", node)
        self.assertEqual(document["management"]["operations"], ["update", "terminal"])
        self.assert_web_server(document)
        defaults = {parameter["name"]: parameter["default"] for parameter in document["install"]["parameters"]}
        self.assertEqual(defaults, {"version": ""})
        # The user's own dsh: no isolation at all, only the prefix's programs on PATH.
        self.assertEqual(document["environment"], {"path": ["{component.core}/bin", "{component.core}"]})
        unix, windows = document["discovery"]
        self.assertEqual(unix["markers"], ["bin/node", "lib/node_modules/@deepseek-ai/dsh/package.json"])
        self.assertEqual(unix["components"], {"core": ".", "node": "bin"})
        self.assertEqual(
            windows["markers"],
            ["node.exe", "node_modules/@deepseek-ai/dsh/package.json", "node_modules/npm/package.json"],
        )
        self.assertEqual(windows["components"], {"core": ".", "node": "node_modules/npm"})
        for signature in (unix, windows):
            # The prefix is the user's Node.js: never deleted with the instance.
            self.assertEqual(signature["external"], ["core", "node"])
            self.assertEqual(signature["values"], defaults)

    def assert_web_server(self, document: dict[str, Any]) -> None:
        [server] = document["servers"]
        self.assertEqual(server["role"], "web")
        self.assertNotIn("command", server)
        self.assertEqual(server["readiness"], {"captured": True, "timeoutSeconds": 180})
        self.assertEqual(server["port"], {"allocate": True})
        self.assertTrue(server["webview"])
        self.assertEqual(server["externalBrowserPath"], "{launch.url}")
        self.assertEqual(server["restart"], "on-failure")

    def test_environment_isolates_npm_node_and_dsh(self) -> None:
        environment = descriptor()["environment"]
        self.assertEqual(environment["unset"], ["npm_config_*", "NPM_CONFIG_*", "NODE_OPTIONS", "NODE_PATH"])
        self.assertEqual(
            environment["vars"],
            {
                "npm_config_userconfig": "{component.core}/.npmrc",
                "npm_config_globalconfig": "{component.node}/etc/npmrc",
                "npm_config_prefix": "{component.core}",
                "npm_config_cache": "{instance.root}/.npm-cache",
                "npm_config_update_notifier": "false",
                "DSH_HOME": "{instance.root}/dsh-home",
                "DSH_AGENTS_HOME": "{instance.root}/agents-home",
            },
        )
        # dsh by name is the instance's: its packages' programs come before
        # everything; the prefix's global programs before Node's own.
        self.assertEqual(
            environment["path"],
            [
                "{component.core}/node_modules/.bin",
                "{component.core}/bin",
                "{component.core}",
                "{component.node}",
                "{component.node}/bin",
            ],
        )

    def test_each_signature_is_the_layout_its_type_plans_for(self) -> None:
        # A tree holding just a signature's markers: the host attaches its root with
        # those components, and the type's plans for those components name what is there.
        cases = [("dsh", 0, "linux"), ("dsh-global", 0, "linux"), ("dsh-global", 1, "windows")]
        for name, index, platform in cases:
            signature = descriptor(name)["discovery"][index]
            with self.subTest(type=name, signature=index), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                for marker in signature["markers"]:
                    (root / marker).parent.mkdir(parents=True, exist_ok=True)
                    if marker == "node":  # the own layout's Node.js directory
                        (root / marker).mkdir()
                    else:
                        (root / marker).write_text("{}")
                mapped = {"core": "core", "node": "node", **signature.get("components", {})}
                paths = {part: (root / path).resolve() for part, path in mapped.items()}
                for part, path in paths.items():
                    self.assertTrue(path.is_dir(), part)
                # The host's rule (InstancePathPolicy::validate_component_layout): no
                # component equals another, only `core` may be the root, and another
                # lies inside it only then. So a prefix's `node` cannot be the prefix.
                node, core = paths["node"], paths["core"]
                self.assertNotEqual(node, core)
                self.assertNotEqual(node, root.resolve())
                self.assertFalse(core.is_relative_to(node))
                if node.is_relative_to(core):
                    self.assertEqual(core, root.resolve())

                external = set(signature.get("external", []))
                sent = layout.Components(
                    layout.Component(paths["core"], "core" in external),
                    layout.Component(paths["node"], "node" in external),
                )
                kind = layout.for_type(name, platform)
                self.assertEqual(layout.holds_node_program(sent, platform), name == "dsh-global")
                self.assertTrue((kind.path(kind.dsh_prefix, sent) / layout.PACKAGE_JSON).is_file())
                if name == "dsh-global":
                    self.assertTrue(kind.path(kind.node, sent).is_file())

    def test_preview_is_a_16_9_png(self) -> None:
        data = (ROOT / descriptor()["preview"]).read_bytes()
        self.assertEqual(data[:8], b"\x89PNG\r\n\x1a\n")
        width, height = int.from_bytes(data[16:20], "big"), int.from_bytes(data[20:24], "big")
        self.assertEqual((width, height), (1280, 720))
        self.assertLess(len(data), 200_000)


class StringsTest(unittest.TestCase):
    def test_locales_hold_the_same_keys(self) -> None:
        self.assertEqual(set(locale("en")), set(locale("zh")))

    def test_every_key_used_is_defined(self) -> None:
        for name in ("dsh", "dsh-global"):
            self.assertEqual(set(descriptor(name)["displayName"]), {"en", "zh"})


class LayoutTest(unittest.TestCase):
    def test_no_link_in_package(self) -> None:
        for path in package.package_files():
            self.assertFalse((ROOT / path).is_symlink())

    def test_built_native_bundle(self) -> None:
        script = (ROOT / "dist/index.js").read_text(encoding="utf-8")
        self.assertIn("__hanafubukiRuntime", script)
        self.assertNotRegex(script, r"(?:from\s*|import\s*)[\"'](?:vue|@hanafubuki/extension-sdk)")
        self.assertNotIn("__hanafubuki/frame.js", script)


class PackageTest(unittest.TestCase):
    def test_archive_holds_the_package_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            archive = package.build(Path(directory))
            self.assertEqual(archive.name, f"{EXTENSION_ID}-{manifest()['version']}.zip")
            with zipfile.ZipFile(archive) as bundle:
                names = set(bundle.namelist())
        for required in (
            "extension.json",
            "types/dsh.json",
            "types/dsh-global.json",
            "locales/en.json",
            "locales/zh.json",
            "images/preview.png",
            "backend/main.py",
            "backend/protocol/backend.py",
            "backend/npm/installed.py",
            "backend/node/probe.py",
            "backend/shared/locale.py",
            "backend/instances/layout.py",
            "backend/configuration/home.py",
            "requirements.txt",
            "launcher/verify.mjs",
            "launcher/launch.py",
            "launcher/start-dsh.mjs",
            "launcher/intercept.mjs",
            "launcher/open-stub.mjs",
            "dist/index.js",
            "dist/style.css",
        ):
            self.assertIn(required, names)
        for name in names:
            self.assertFalse(name.startswith(("web/", "tests/", "scripts/", ".git")), name)
            self.assertNotIn("__pycache__", name)

    def test_latest_json_offers_the_archive_as_its_release_publishes_it(self) -> None:
        version = manifest()["version"]
        with tempfile.TemporaryDirectory() as directory:
            archive = package.build(Path(directory))
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            entries = json.loads((Path(directory) / "latest.json").read_text(encoding="utf-8"))
        self.assertEqual(
            entries,
            [
                {
                    "version": version,
                    "download_url": "https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/download/"
                    f"v{version}/{EXTENSION_ID}-{version}.zip",
                    "sha256": digest,
                    "platform": "any",
                    "architecture": "any",
                }
            ],
        )

    def test_latest_json_needs_a_github_release_source(self) -> None:
        with self.assertRaises(ValueError):
            package.latest(Path("x.zip"), "1.0.0", "https://example.com/latest.json")


if __name__ == "__main__":
    unittest.main()
