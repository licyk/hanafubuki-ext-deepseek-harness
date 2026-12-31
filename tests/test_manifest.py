"""The package as the host reads it: the manifest, what it contributes, its strings, its frame and its archive."""

from __future__ import annotations

import hashlib
import json
import os
import re
import sys
import tempfile
import tomllib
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
    return tomllib.loads((ROOT / "hanafubuki-extension.toml").read_text(encoding="utf-8"))


def descriptor(name: str = "dsh") -> dict[str, Any]:
    return tomllib.loads((ROOT / "types" / f"{name}.toml").read_text(encoding="utf-8"))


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
        self.assertEqual(document["engines"], {"hanafubuki": ">=0.4.80, <0.5", "api": 2})
        self.assertEqual(
            document["update"],
            {"url": "https://github.com/licyk/hanafubuki-ext-deepseek-harness/releases/latest/download/latest.json"},
        )
        self.assertEqual(
            document["backend"],
            {"python": "backend/main.py", "requirements": "requirements.txt", "sdWebuiAllInOne": True},
        )
        self.assertTrue((ROOT / document["backend"]["python"]).is_file())
        self.assertEqual(document["permissions"]["instances"], "own-types")
        self.assertTrue(document["permissions"]["processes"])
        overview = document["contributes"]["settingsOverview"]
        assert overview["icon"] == {"lucide": "settings-2"}
        assert overview["order"] == 10
        assert set(overview["help"]) == {"en", "zh"}
        for language in ("en", "zh"):
            assert all(term in overview["help"][language] for term in ('dsh-home', 'DSH_AGENTS_HOME', 'npm', 'Node.js'))

    def test_every_contributed_path_exists(self) -> None:
        contributes = manifest()["contributes"]
        self.assertEqual(
            sorted(path.name for path in ROOT.glob(contributes["instanceTypes"])), ["dsh-global.toml", "dsh.toml"]
        )
        self.assertTrue((ROOT / contributes["settings"]).is_file())
        for name in ("en", "zh"):
            self.assertTrue((ROOT / contributes["locales"].replace("{locale}", name)).is_file())
        for entry in contributes["ui"]:
            self.assertTrue((ROOT / (entry.get("entry") or entry["source"])).is_file(), entry)
        for name in ("dsh", "dsh-global"):
            self.assertTrue((ROOT / descriptor(name)["preview"]).is_file())
        for script in ("launch.py", "start-dsh.mjs", "intercept.mjs", "open-stub.mjs"):
            self.assertTrue((ROOT / "launcher" / script).is_file(), script)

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
        [frame] = [entry for entry in manifest()["contributes"]["ui"] if entry.get("id") == "configuration"]
        self.assertEqual(frame["management"]["operations"], ["copy-user-home"])
        self.assertEqual(document["management"]["operations"], ["update", "terminal", "update-check", "copy-user-home"])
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
                "DSH_HOME": {"value": "{instance.root}/dsh-home", "whenSetting": "useInstanceHome"},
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
        used = set()
        for path in (
            ROOT / "types" / "dsh.toml",
            ROOT / "types" / "dsh-global.toml",
            ROOT / "schemas" / "settings.json",
        ):
            used |= set(KEY.findall(path.read_text(encoding="utf-8")))
        self.assertTrue(used)
        for name in ("en", "zh"):
            self.assertEqual(used - set(locale(name)), set(), name)


class LayoutTest(unittest.TestCase):
    def test_no_link_anywhere_in_the_folder(self) -> None:
        # A development link refuses the whole folder for one (web/node_modules included).
        links = [
            os.path.relpath(os.path.join(directory, name), ROOT)
            for directory, directories, files in os.walk(ROOT)
            for name in directories + files
            if os.path.islink(os.path.join(directory, name))
        ]
        self.assertEqual(links, [])

    def test_built_frame_fits_the_frame_policy(self) -> None:
        page = (ROOT / "ui" / "versions" / "index.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script\b([^>]*)>(.*?)</script>", page, re.S)
        self.assertTrue(scripts)
        for attributes, body in scripts:
            self.assertEqual(body.strip(), "", "an inline script is refused")
            self.assertIn('src="./', attributes)
        self.assertNotRegex(page, r"""(src|href)="/""")
        # The application's UI kit, then its components' styles, from the package root, before the page's own.
        kit = page.index('href="../../__hanafubuki/ui.css"')
        components = page.index('href="../../__hanafubuki/ui-components.css"')
        self.assertLess(kit, components)
        self.assertLess(components, page.index('href="./index.css"'))
        script = (ROOT / "ui" / "versions" / "index.js").read_text(encoding="utf-8")
        # From ui/versions/index.js, ../../ is the package root, where the host serves the client,
        # Vue and the component bundle. The page imports only those: Vue is the host's
        # `__hanafubuki/vue.js`, the one runtime `ui.js` (importing `./vue.js`) shares.
        imported = set(re.findall(r"""(?:\bfrom|\bimport)\s*\(?\s*["']([^"']+)["']""", script))
        self.assertEqual(
            imported,
            {"../../__hanafubuki/frame.js", "../../__hanafubuki/ui.js", "../../__hanafubuki/vue.js"},
        )
        self.assertNotRegex(script, r"\bfetch\(|new Function|\beval\(")
        self.assertFalse((ROOT / "__hanafubuki").exists())


class PackageTest(unittest.TestCase):
    def test_archive_holds_the_package_only(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            archive = package.build(Path(directory))
            self.assertEqual(archive.name, f"{EXTENSION_ID}-{manifest()['version']}.zip")
            with zipfile.ZipFile(archive) as bundle:
                names = set(bundle.namelist())
        for required in (
            "hanafubuki-extension.toml",
            "types/dsh.toml",
            "types/dsh-global.toml",
            "locales/en.json",
            "locales/zh.json",
            "schemas/settings.json",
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
            "schemas/overview.json",
            "ui/node/index.html",
            "ui/configuration/index.html",
            "ui/versions/index.html",
            "ui/versions/index.js",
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
