"""Exercise the backend through the Kardia process transport with recorded host data."""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Event, Thread
from typing import Any
from unittest.mock import patch
from uuid import uuid4

from hanafubuki_sdk import HostClient

from configuration import home
from node.platforms import machine_arch
from protocol.backend import Backend
from protocol.transport import ProviderApp
from shared import remote
from tests.support import FIXTURES, TYPE_ID

GLOBAL_TYPE_ID = "io.github.licyk.deepseek-harness:dsh-global"

ARCH = machine_arch()
NO_SHELL_NODE = unittest.skipIf(sys.platform == "win32", "the fake node is a shell script")


class FakeHost:
    """Speaks the protocol to a backend process and answers what it asks."""

    def __init__(
        self,
        data_dir: Path,
        instance_root: Path,
        user_home: Path,
        listed: dict[str, Any],
        platform: str = "linux",
        settings: dict | None = None,
    ) -> None:
        self.platform = platform
        self.settings = settings or {}
        self.instance_root = instance_root
        self.cache_root = data_dir / "shared-cache"
        # The instance `instances.ofType` lists: its id, type and components.
        self.listed = listed
        self.running = False
        self.fail_fetches = False
        # What the instance's install values are, as `instances.configuration`
        # answers them (Hanafubuki 0.4 reads them for the versions page).
        self.configuration: dict[str, Any] = {}
        self.refused: set[str] = set()
        self.fetched: list[str] = []
        self.calls: list[tuple[str, Any]] = []
        self.versions = {
            "0.2.2": {},
            "0.3.0": {"engines": {"node": ">=24.9.0"}},
            "0.4.0-rc.1": {"engines": {"node": "^24.22.3 || >=26.13.1"}},
        }
        owner = self
        self.home_patch = patch.object(Path, "home", return_value=user_home)
        self.home_patch.start()
        self.network_patch = patch.object(remote, "download", side_effect=self._download)
        self.network_patch.start()
        self.registrations = []

        class Bridge(BaseHTTPRequestHandler):
            def do_POST(self):
                assert self.headers["Authorization"] == "Bearer synthetic-test"
                data = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
                result = owner._answer(data["method"], data["payload"])
                raw = json.dumps(result).encode()
                self.send_response(400 if "error" in result else 200)
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def log_message(self, *_):
                pass

        self.bridge = ThreadingHTTPServer(("127.0.0.1", 0), Bridge)
        self.bridge_thread = Thread(target=self.bridge.serve_forever, daemon=True)
        self.bridge_thread.start()
        self.app = ProviderApp(
            HostClient(
                "io.github.licyk.deepseek-harness",
                0,
                str(data_dir),
                f"http://127.0.0.1:{self.bridge.server_port}",
                "synthetic-test",
            ),
            Backend(),
        )
        self.server = self.app.create_server(0)
        self.thread = Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.app.register()

    def _download(self, host, url, path):
        if self.fail_fetches or "download.fetch" in self.refused:
            raise OSError("network unreachable")
        self.fetched.append(url)
        _serve(url, path, self.versions)

    def _wire(self, path, data, bearer=True):
        headers = {"Content-Type": "application/json"}
        if bearer:
            headers["Authorization"] = "Bearer synthetic-test"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.server.server_port}{path}", data=json.dumps(data).encode(), headers=headers
        )
        try:
            with urllib.request.urlopen(req, timeout=10) as res:
                return {"result": json.loads(res.read())}
        except urllib.error.HTTPError as error:
            payload = json.loads(error.read())
            return {
                "error": {
                    "code": payload.get("code", -32602 if error.code == 400 else -32003),
                    "message": payload.get("error"),
                }
            }

    def request(self, method: str, params: Any = None) -> dict[str, Any]:
        params = dict(params or {})
        self.app.refresh_locations()
        if method.startswith("provider.") and method != "provider.manage.copy-user-home":
            hook = {
                "validateSpec": "validate_spec",
                "installOptions": "install_options",
                "installPlan": "install_plan",
                "launchPlan": "launch_plan",
                "checkUpdate": "check_update",
            }[method.split(".")[-1]]
            params["typeId"] = params.pop("type")
            if "instance" in params:
                params["instance"] = {**params["instance"], "root": str(self.instance_root)}
                # Preserve actual host component ownership via authoritative snapshot.
                if params["instance"]["components"] != self.listed["components"]:
                    self.app.known = {}
            answer = self._wire(f"/{self.app.capability}/provider/{hook}", params, bearer=False)
            if "result" in answer:
                key = {"install_plan": "steps", "install_options": "options", "validate_spec": "issues"}.get(hook)
                if key:
                    answer["result"] = {key: answer["result"]}
            return answer
        if method == "ui.panel.query":
            method, payload = "overview", params["context"]
        elif method == "ui.frame.call":
            method, payload = params["method"], {**(params.get("params") or {}), **params["context"]}
        elif method == "provider.manage.copy-user-home":
            # Simulate the host coordinator rejecting a running instance.
            if self.running:
                return {"error": {"code": -32003, "message": "instance running"}}
            answer = self.operation(params)
            if "result" in answer:
                return {"result": answer["result"]["result"]}
            return answer
        else:
            method, payload = method, params
        answer = self._wire("/rpc", {"method": method, "payload": payload})
        if "result" in answer and "result" in answer["result"]:
            return {"result": answer["result"]["result"]}
        return answer

    def operation(self, params, *, task_id=None, values=None, instance_location=None):
        data = {
            "typeId": params["type"],
            "operation": "copy-user-home",
            "taskId": task_id or str(uuid4()),
            "instance": instance_location or {**params["instance"], "root": str(self.instance_root)},
            "values": values
            if values is not None
            else {
                "requestId": task_id or str(uuid4()),
                "expectedInstanceIdentity": "test-id",
                "expectedConfigRevision": 1,
                "expectedTypeId": params["type"],
            },
        }
        return self._wire(f"/{self.app.capability}/provider/operation", data, bearer=False)

    def cancel_operation(self, task_id):
        return self._wire(
            f"/{self.app.capability}/provider/operation_cancel",
            {
                "typeId": TYPE_ID,
                "operation": "copy-user-home",
                "taskId": task_id,
            },
            bearer=False,
        )

    def _answer(self, method: str, params: dict[str, Any]) -> dict[str, Any]:
        self.calls.append((method, params))
        if method in self.refused:
            return {"error": {"code": -32002, "message": f"{method} refused"}}
        if method == "host.info":
            result = {
                "appVersion": "0.5.3",
                "platform": self.platform,
                "preferences": {"locale": "zh", "network": {"proxyMode": "disabled"}},
            }
        elif method == "extensions.settings.get":
            result = self.settings
        elif method == "instances.register_type":
            self.registrations.append(params)
            result = {"typeId": params["id"]}
        elif method in ("instances.list", "instances.get"):
            snap = {
                "instance": {"id": "dsh-1", "componentPaths": self.listed["components"], "configRevision": 1},
                "installDir": str(self.instance_root),
                "install": {
                    "type": self.listed["type"],
                    "instanceIdentity": "test-id",
                    "spec": self.configuration,
                    "lifecycle": {"state": "ready"},
                },
            }
            result = [snap] if method == "instances.list" else snap
        elif method.startswith("tasks."):
            result = {"id": "test-task"}
        else:
            return {"error": {"code": -32601, "message": f"no method {method}"}}
        return {"result": result}

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()
        self.bridge.shutdown()
        self.bridge.server_close()
        self.bridge_thread.join()
        self.network_patch.stop()
        self.home_patch.stop()


def _serve(url: str, destination: Path, versions: dict[str, Any]) -> None:
    # The recorded index and 24.11.0's SHASUMS; another release's SHASUMS
    # lists its Linux archives with a made-up digest.
    if url.endswith("/@deepseek-ai%2Fdsh"):
        document = {"dist-tags": {"latest": "0.4.0-rc.1"}, "versions": versions}
        destination.write_text(json.dumps(document), encoding="utf-8")
        return
    if url.endswith("/index.json"):
        shutil.copyfile(FIXTURES / "node-index.json", destination)
        return
    version = url.rsplit("/", 2)[-2]
    if version == "v24.11.0":
        shutil.copyfile(FIXTURES / "node-v24.11.0-SHASUMS256.txt", destination)
        return
    names = [f"node-{version}-linux-{ARCH}.tar.xz", f"node-{version}-linux-{ARCH}-musl.tar.xz"]
    destination.write_text("".join(f"{'ab' * 32}  {name}\n" for name in names), encoding="utf-8")


def instance(
    core: Path, node: Path, core_external: bool = False, node_external: bool = False, type_id: str = TYPE_ID
) -> dict[str, Any]:
    """The instance as a provider call sends it and ``instances.ofType`` lists it (``type`` too)."""
    return {
        "id": "dsh-1",
        "type": type_id,
        "components": {
            "core": {"path": str(core), "external": core_external},
            "node": {"path": str(node), "external": node_external},
        },
    }


def fake_node(path: Path, version: str) -> Path:
    """A ``node`` program that answers ``--version`` as Node.js ``version`` would."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(f"#!/bin/sh\necho v{version}\n")
    path.chmod(0o755)
    return path


class BackendProtocolTest(unittest.TestCase):
    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())
        self.root = self.directory / "instance"
        self.user = self.directory / "user"
        self.user.mkdir()
        (self.root / "core").mkdir(parents=True)
        self.instance = instance(self.root / "core", self.root / "node")
        self.host = FakeHost(self.directory / "data", self.root, self.user, self.instance)

    def tearDown(self) -> None:
        self.host.close()
        shutil.rmtree(self.directory, ignore_errors=True)

    def plan(self, kind: str, values: dict[str, Any], sent: dict[str, Any] | None = None) -> list[dict[str, Any]]:
        params = {"type": TYPE_ID, "kind": kind, "values": values, "instance": sent or self.instance}
        answer = self.host.request("provider.installPlan", params)
        self.assertIn("result", answer, answer)
        return answer["result"]["steps"]

    def status(self) -> dict[str, Any]:
        params = {"frame": "versions", "method": "status", "params": None, "context": {"instanceId": "dsh-1"}}
        return self.host.request("ui.frame.call", params)["result"]

    def test_status_is_fresh_between_section_switches(self):
        self.install_dsh("0.3.0")
        self.runtime()
        (self.root / "node" / "bin" / "node").unlink(missing_ok=True)
        self.assertIsNone(self.status()["node"])

    def test_health_registration_and_capability(self):
        self.assertEqual([x["id"] for x in self.host.registrations], ["dsh", "dsh-global"])
        self.assertTrue(self.host.registrations[1]["descriptor"]["attachOnly"])
        self.assertEqual(
            self.host._wire("/rpc", {"method": "status", "payload": {"instanceId": "dsh-1"}}, False)["error"][
                "message"
            ],
            "Unauthorized",
        )
        self.host.settings = {"useInstanceHome": False}
        self.host.request("settings.apply", {})
        self.assertNotIn("DSH_HOME", self.host.registrations[-1]["descriptor"]["environment"]["vars"])

    def test_provider_rejects_browser_and_wrong_capability(self):
        url = f"http://127.0.0.1:{self.host.server.server_port}"
        body = json.dumps({"typeId": TYPE_ID, "values": {}}).encode()
        for path, headers, status in (
            ("/wrong/provider/validate_spec", {}, 404),
            (f"/{self.host.app.capability}/provider/validate_spec", {"Origin": "http://evil.localhost"}, 403),
        ):
            request = urllib.request.Request(
                url + path, data=body, headers={"Content-Type": "application/json", **headers}
            )
            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(request, timeout=3)
            self.assertEqual(raised.exception.code, status)
        self.assertFalse(self.host.fetched)

    def test_overview_uses_installed_versions_without_fetching(self) -> None:
        self.install_dsh("0.4.0-rc.1")
        params = {"panel": "overview", "block": "runtime", "context": {"instanceId": "dsh-1"}}
        answer = self.host.request("ui.panel.query", params)
        columns = ["label", "value"]
        self.assertIn(["dsh", "0.4.0-rc.1"], [[row[key] for key in columns] for row in answer["result"]["rows"]])
        self.assertFalse(self.host.fetched)

    def test_launch_plan(self) -> None:
        params = {"type": TYPE_ID, "role": "web", "port": 4000, "values": {}, "instance": self.instance}
        answer = self.host.request("provider.launchPlan", params)["result"]
        self.assertEqual(answer["argv"][:2], ["{host.python}", "{extension.root}/launcher/launch.py"])
        self.assertIn("{component.node}/bin/node", answer["argv"])
        self.assertEqual(answer["env"], {})
        unknown = self.host.request("provider.launchPlan", {**params, "role": "api"})
        self.assertEqual(unknown["error"]["code"], -32602)

    def test_npm_install_points_its_cache_at_the_hosts_shared_directory(self):
        steps = self.plan("install", {"version": "0.3.0", "nodeVersion": "24.11.0"})
        self.assertEqual(steps[2]["env"], {"npm_config_cache": str(self.directory / "data" / "npm-cache")})
        self.assertEqual(steps[3].get("env", {}), {})
        self.assertTrue((self.directory / "data" / "npm-cache").is_dir())

    @NO_SHELL_NODE
    def test_frame_status_of_an_external_node_from_the_listed_components(self) -> None:
        mine = self.directory / "my-node"
        fake_node(mine / "bin" / "node", "25.9.0")
        # The frame's call carries only the id; `instances.ofType` lists the components.
        self.host.listed = instance(self.root / "core", mine, node_external=True)
        status = self.status()
        self.assertEqual(status["nodeSource"], "own")
        self.assertEqual(status["node"], "25.9.0")
        self.assertEqual(status["nodePath"], str(mine / "bin" / "node"))

    def test_a_prefix_an_earlier_version_attached_as_dsh_is_refused(self) -> None:
        # Its `node` (the prefix's `bin`) is owned: a plan would unpack Node.js over it.
        prefix = self.directory / "nodejs"
        fake_node(prefix / "bin" / "node", "24.11.0")
        legacy = instance(prefix, prefix / "bin")
        self.host.listed = legacy
        self.host.instance_root = prefix
        for method, params in (
            ("provider.installPlan", {"type": TYPE_ID, "kind": "update", "values": {}, "instance": legacy}),
            ("provider.launchPlan", {"type": TYPE_ID, "role": "web", "port": 1, "values": {}, "instance": legacy}),
        ):
            refused = self.host.request(method, params)
            self.assertEqual(refused["error"]["code"], -32003, refused)
            self.assertTrue(refused["error"]["message"])
        self.assertTrue((prefix / "bin" / "node").is_file())

    def install_dsh(self, version: str) -> None:
        package = self.root / "core" / "node_modules" / "@deepseek-ai" / "dsh"
        package.mkdir(parents=True, exist_ok=True)
        record = {"name": "@deepseek-ai/dsh", "version": version, **self.host.versions.get(version, {})}
        (package / "package.json").write_text(json.dumps(record))

    def runtime(self, version: str = "24.22.3") -> None:
        fake_node(self.root / "node" / "bin" / "node", version)
        npm = self.root / "node" / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
        npm.parent.mkdir(parents=True, exist_ok=True)
        npm.touch()

    def options(self, source: str, values: dict[str, str] | None = None, refresh: bool = False) -> list[dict[str, Any]]:
        params = {"type": TYPE_ID, "source": source, "values": values or {}, "refresh": refresh}
        return self.host.request("provider.installOptions", params)["result"]["options"]

    def check(self) -> dict[str, Any]:
        params = {"type": TYPE_ID, "values": {"version": "0.4.0-rc.1"}, "instance": self.instance}
        return self.host.request("provider.checkUpdate", params)["result"]

    def test_offline_validation_rejects_tags_but_supports_legacy_node_major(self):
        for raw in ["latest", "next", "--bad", "git+https://x", "0.3.x"]:
            reply = self.host.request("provider.validateSpec", {"type": TYPE_ID, "values": {"version": raw}})
            self.assertIn("完整", reply["result"]["issues"]["version"])
        for version in ("", "0.4.0-rc.1"):
            reply = self.host.request(
                "provider.validateSpec", {"type": TYPE_ID, "values": {"version": version, "nodeVersion": "24"}}
            )
            self.assertEqual(reply["result"]["issues"], {})
        self.assertFalse(self.host.fetched)

    def test_cache_damage_and_invalid_mirrors_do_not_block_local_status(self) -> None:
        self.install_dsh("0.3.0")
        before = self.options("dshVersions")
        cache = next((self.directory / "data" / "cache").glob("registry-*"))
        cache.write_text("{", encoding="utf-8")
        self.assertEqual(self.status()["installed"], "0.3.0")
        self.assertEqual(self.options("dshVersions"), before)
        self.assertEqual(len(self.host.fetched), 2)
        self.host.settings = {"npmRegistry": "file:///tmp/npm", "nodeMirror": "https://a:b@mirror.test"}
        self.assertIsNone(self.status()["registry"])
        self.assertEqual(self.status()["installed"], "0.3.0")
        reply = self.host.request(
            "ui.panel.query", {"panel": "overview", "block": "runtime", "context": {"instanceId": "dsh-1"}}
        )
        self.assertIn("result", reply)
        for source in ("dshVersions", "nodeVersions"):
            response = self.host.request(
                "provider.installOptions", {"type": TYPE_ID, "source": source, "values": {}, "refresh": True}
            )
            self.assertEqual(response["error"]["code"], -32602)
        self.assertEqual(len(self.host.fetched), 2)

    def test_full_catalogues_are_sorted_and_share_downloads_with_management(self):
        default, *items = self.options("dshVersions")
        self.assertEqual(default, {"value": "", "label": "最新正式版 · 0.3.0", "disabled": False})
        self.assertEqual([o["value"] for o in items], ["0.4.0-rc.1", "0.3.0", "0.2.2"])
        self.assertIn("预览版", items[0]["label"])
        self.assertIn("正式版", items[1]["label"])
        rows = self.options("nodeVersions", {"version": "0.4.0-rc.1"})
        self.assertEqual(len(rows), len(json.loads((FIXTURES / "node-index.json").read_text())))
        self.assertEqual(rows[0]["value"], "27.0.0-alpha.0.0.0")
        by_id = {o["value"]: o for o in rows}
        self.assertTrue(by_id["25.9.0"]["disabled"])
        self.assertFalse(by_id["26.13.1"]["disabled"])
        self.assertIn("Lithium", by_id["26.13.1"]["label"])
        self.options("nodeVersions", {"version": "0.3.0"})
        self.install_dsh("0.4.0-rc.1")
        for frame, method in [("versions", "versions"), ("node", "nodes")]:
            answer = self.host.request(
                "ui.frame.call", {"frame": frame, "method": method, "context": {"instanceId": "dsh-1"}}
            )["result"]
            self.assertTrue(answer["rows"])
        self.assertEqual(len(self.host.fetched), 2)
        self.assertFalse(any("SHASUMS" in u for u in self.host.fetched))

    def test_preview_only_blocks_automatic_install_but_not_rediscovery(self):
        self.host.versions = {"0.4.0-rc.1": {}}
        self.host.settings = {"trackPreviews": False}
        default = self.options("dshVersions")[0]
        self.assertIn("暂无正式版", default["label"])
        self.assertTrue(default["disabled"])
        self.assertEqual(default["value"], "")
        reply = self.host.request("provider.validateSpec", {"type": TYPE_ID, "values": {}})
        self.assertEqual(reply["result"]["issues"], {})
        reply = self.host.request(
            "provider.installPlan", {"type": TYPE_ID, "kind": "install", "instance": self.instance, "values": {}}
        )
        self.assertIn("暂无正式版", reply["error"]["message"])
        steps = self.plan("install", {"version": "0.4.0-rc.1"})
        self.assertEqual(steps[2]["command"][-1], "@deepseek-ai/dsh@0.4.0-rc.1")
        self.install_dsh("0.4.0-rc.1")
        self.assertFalse(self.check()["hasUpdate"])
        self.assertIsNone(self.check()["latest"])

    @NO_SHELL_NODE
    def test_preview_tracking_reaches_the_highest_prerelease(self):
        self.host.settings = {}
        steps = self.plan("install", {})
        self.assertEqual(steps[2]["command"][-1], "@deepseek-ai/dsh@0.4.0-rc.1")
        # Simulate the runtime installed by the completed initial plan.
        self.runtime()
        self.install_dsh("0.4.0-rc.1")
        answer = self.check()
        self.assertFalse(answer["hasUpdate"])
        self.assertEqual(answer["latest"], "0.4.0-rc.1")
        self.install_dsh("0.3.0")
        answer = self.check()
        self.assertTrue(answer["hasUpdate"])
        self.assertEqual(answer["latest"], "0.4.0-rc.1")
        steps = self.plan("update", {})
        self.assertEqual(steps[1]["command"][-1], "@deepseek-ai/dsh@0.4.0-rc.1")

    def test_stable_channel_resolves_the_newest_stable_and_compatible_lts(self):
        self.host.settings = {"trackPreviews": False}
        steps = self.plan("install", {})
        self.assertEqual([s["kind"] for s in steps], ["download", "write-file", "run", "run", "write-file"])
        self.assertIn("v26.13.1", steps[0]["url"])
        self.assertEqual(steps[0]["sha256"], "ab" * 32)
        self.assertEqual(steps[2]["command"][-1], "@deepseek-ai/dsh@0.3.0")
        self.assertEqual(steps[3]["command"][-2:], ["0.3.0", "26.13.1"])
        self.assertIn("nodeVersion=\n", steps[4]["content"])

    @NO_SHELL_NODE
    def test_stable_updates_never_follow_a_preview_or_change_the_runtime(self):
        self.host.settings = {"trackPreviews": False}
        self.runtime()
        self.install_dsh("0.2.2")
        self.assertTrue(self.check()["hasUpdate"])
        self.assertEqual(self.check()["latest"], "0.3.0")
        steps = self.plan("update", {})
        self.assertEqual(steps[1]["command"][-1], "@deepseek-ai/dsh@0.3.0")
        self.assertFalse(any(step["kind"] == "download" for step in steps))
        # A named update is an explicit switch, independent of automatic preview tracking.
        preview = self.plan("update", {"version": "0.4.0-rc.1"})
        self.assertEqual(preview[1]["command"][-1], "@deepseek-ai/dsh@0.4.0-rc.1")
        self.assertFalse(any(step["kind"] == "download" for step in preview))
        self.assertEqual(len(self.host.fetched), 1)
        for version in ("0.3.0", "0.4.0-rc.1"):
            self.install_dsh(version)
            self.assertFalse(self.check()["hasUpdate"])
            reply = self.host.request(
                "provider.installPlan", {"type": TYPE_ID, "kind": "update", "values": {}, "instance": self.instance}
            )
            self.assertIn("error", reply)
        self.assertEqual(self.plan("reinstall", {"version": "0.2.2"})[-2]["command"][-2], "0.2.2")

    @NO_SHELL_NODE
    def test_measured_runtime_wins_over_receipt_and_rebuild_is_explicit(self):
        self.runtime("24.11.0")
        (self.root / "core" / "hanafubuki-install.txt").write_text("version=next\nnodeVersion=24\nnode=24.9.0\n")
        self.host.configuration = {"version": "next", "nodeVersion": "24"}
        info = self.status()
        self.assertEqual(info["node"], "24.11.0")
        self.assertEqual(info["recordedNode"], "24.9.0")
        self.assertTrue(info["legacySelector"])
        self.assertEqual(info["nodeVersion"], "24")
        steps = self.plan("reinstall", {"version": "0.3.0", "nodeVersion": "24"})
        self.assertEqual(steps[0]["kind"], "write-file")
        params = {
            "type": TYPE_ID,
            "instance": self.instance,
            "kind": "reinstall",
            "values": {"version": "0.3.0", "nodeVersion": "24"},
            "recreateComponents": ["node"],
        }
        rebuilt = self.host.request("provider.installPlan", params)["result"]["steps"]
        self.assertEqual(rebuilt[0]["kind"], "download")
        self.assertIn("v24.22.3", rebuilt[0]["url"])

    @NO_SHELL_NODE
    def test_can_switch_node_while_keeping_a_preview_and_handle_non_intersecting_ranges(self):
        self.runtime("24.11.0")
        self.install_dsh("0.4.0-rc.1")
        steps = self.plan("reinstall", {"version": "0.4.0-rc.1", "nodeVersion": "26.13.1"})
        self.assertIn("v26.13.1", steps[0]["url"])
        self.assertEqual(steps[2]["command"][-1], "@deepseek-ai/dsh@0.4.0-rc.1")
        reply = self.host.request(
            "provider.installPlan",
            {
                "type": TYPE_ID,
                "instance": self.instance,
                "kind": "reinstall",
                "values": {"version": "0.4.0-rc.1", "nodeVersion": "25.9.0"},
            },
        )
        self.assertIn("^24.22.3", reply["error"]["message"])

    @NO_SHELL_NODE
    def test_external_node_is_measured_and_never_replaced(self):
        self.instance["components"]["node"]["external"] = True
        self.runtime("24.11.0")
        params = {"type": TYPE_ID, "instance": self.instance, "kind": "reinstall", "values": {"version": "0.4.0-rc.1"}}
        self.assertIn("^24.22.3", self.host.request("provider.installPlan", params)["error"]["message"])
        self.runtime()
        steps = self.plan("reinstall", {"version": "0.4.0-rc.1"})
        self.assertFalse(any(s["kind"] == "download" for s in steps))
        npm = self.root / "node" / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
        npm.unlink()
        self.assertIn(
            "npm-cli.js", self.host.request("provider.validateSpec", params)["result"]["issues"]["nodeVersion"]
        )
        self.assertEqual(len(self.host.fetched), 1)

    def test_cache_is_namespaced_and_manual_refresh_reports_failure(self):
        self.host.settings = {"trackPreviews": False}
        self.options("dshVersions")
        self.host.settings = {"trackPreviews": False, "npmRegistry": "https://registry.npmmirror.com"}
        self.assertEqual(self.status()["registry"], "https://registry.npmmirror.com")
        self.assertEqual(len(self.host.fetched), 1)
        self.options("dshVersions")
        self.assertEqual(len(self.host.fetched), 2)
        self.assertIn("npmmirror.com", self.host.fetched[-1])
        self.host.fail_fetches = True
        self.assertTrue(self.options("dshVersions"))
        params = {"type": TYPE_ID, "source": "dshVersions", "refresh": True}
        self.assertIn("error", self.host.request("provider.installOptions", params))
        self.assertTrue(self.options("dshVersions"))
        self.host.fail_fetches = False
        steps = self.plan("install", {"nodeVersion": "24.11.0"})
        self.assertIn("registry=https://registry.npmmirror.com", steps[1]["content"])

    def test_no_direct_fallback_when_the_host_refuses_an_official_source(self):
        self.host.refused.add("download.fetch")
        response = self.host.request("provider.installOptions", {"type": TYPE_ID, "source": "nodeVersions"})
        self.assertEqual(response["error"]["code"], -32003)

    def test_all_frames_follow_the_mount_and_home_switch(self):
        self.host.configuration = {"nodeVersion": "lts"}
        for frame in ("versions", "node", "configuration", "overview"):
            reply = self.host.request(
                "ui.frame.call",
                {
                    "frame": frame,
                    "method": "status",
                    "params": {"instanceId": "forged"},
                    "context": {"instanceId": "dsh-1"},
                },
            )
            self.assertEqual(reply["result"]["instanceId"], "dsh-1")
            self.assertEqual(reply["result"]["nodeVersion"], "lts")
        self.assertEqual(self.status()["homePath"], str(self.root / "dsh-home"))
        self.host.settings = {"useInstanceHome": False}
        self.assertIsNone(self.status()["homePath"])
        self.assertEqual(self.status()["agentsPath"], str(self.root / "agents-home"))

    def test_only_the_exclusive_operation_copies_missing_files(self):
        source = self.user / ".dsh"
        source.mkdir()
        (source / "state").write_text("private")
        agents = self.user / ".agents"
        agents.mkdir()
        (agents / "profile").write_text("agent")
        params = {"type": TYPE_ID, "instance": self.instance}
        method = "provider.manage.copy-user-home"
        rejected = self.host.request(
            "ui.frame.call", {"frame": "configuration", "method": "copy-user-home", "context": {"instanceId": "dsh-1"}}
        )
        self.assertIn("error", rejected)
        self.host.running = True
        self.assertIn("error", self.host.request(method, params))
        self.host.running = False
        self.host.settings = {"useInstanceHome": False}
        self.assertIn("error", self.host.request(method, params))
        self.host.settings = {}
        answer = self.host.request(method, params)
        self.assertIn("result", answer, answer)
        reply = answer["result"]
        self.assertEqual(reply["copied"], 2)
        self.assertEqual((self.root / "agents-home" / "profile").read_text(), "agent")
        self.assertEqual((self.root / "dsh-home" / "state").read_text(), "private")
        self.assertEqual(self.host.request(method, params)["result"]["copied"], 0)
        self.assertFalse(any(name.startswith("tasks.") for name, _ in self.host.calls))

    def test_operation_rechecks_identity_revision_and_location_under_lease(self):
        source = self.user / ".dsh"
        source.mkdir()
        (source / "state").write_text("private")
        params = {"type": TYPE_ID, "instance": self.instance}
        correct = {
            "requestId": "guard-test",
            "expectedInstanceIdentity": "test-id",
            "expectedConfigRevision": 1,
            "expectedTypeId": TYPE_ID,
        }
        for bad in (
            {},
            {**correct, "expectedInstanceIdentity": "stale"},
            {**correct, "expectedConfigRevision": 2},
            {**correct, "expectedTypeId": GLOBAL_TYPE_ID},
        ):
            self.assertIn("error", self.host.operation(params, values=bad))
        forged = {**self.instance, "root": str(self.directory / "other")}
        self.assertIn("error", self.host.operation(params, instance_location=forged))
        self.assertFalse((self.root / "dsh-home").exists())
        self.assertIn(
            "error",
            self.host._wire(
                "/rpc",
                {
                    "method": "copy-user-home",
                    "payload": {
                        "instanceId": "dsh-1",
                        "identity": "test-id",
                        "revision": 1,
                        "stopped": True,
                    },
                },
            ),
        )

    def test_provider_cancellation_before_and_during_copy(self):
        source = self.user / ".dsh"
        source.mkdir()
        (source / "state").write_text("private")
        params = {"type": TYPE_ID, "instance": self.instance}
        early, active = str(uuid4()), str(uuid4())
        self.assertIn("result", self.host.cancel_operation(early))
        self.assertIn("error", self.host.operation(params, task_id=early))
        self.assertFalse((self.root / "dsh-home").exists())
        entered, proceed = Event(), Event()
        results = []
        real_copy = home.copy_missing

        def delayed(source, target, check):
            entered.set()
            self.assertTrue(proceed.wait(5))
            return real_copy(source, target, check)

        with patch.object(home, "copy_missing", side_effect=delayed):
            worker = Thread(target=lambda: results.append(self.host.operation(params, task_id=active)))
            worker.start()
            try:
                self.assertTrue(entered.wait(5), results)
                for instance_id, request_id, task_id in (
                    ("dsh-1", active, active),
                    ("other", active, None),
                    ("dsh-1", "wrong", None),
                ):
                    response = self.host._wire(
                        "/rpc",
                        {
                            "method": "active-copy",
                            "payload": {
                                "instanceId": instance_id,
                                "requestId": request_id,
                            },
                        },
                    )
                    self.assertEqual(response["result"]["result"], {"taskId": task_id})
                self.assertIn(
                    "error",
                    self.host._wire(
                        "/rpc",
                        {
                            "method": "active-copy",
                            "payload": {
                                "instanceId": "dsh-1",
                                "requestId": active,
                            },
                        },
                        bearer=False,
                    ),
                )
                self.assertIn("result", self.host.cancel_operation(active))
            finally:
                proceed.set()
                worker.join(8)
        self.assertFalse(worker.is_alive())
        self.assertIn("error", results[0])
        self.assertFalse((self.root / "dsh-home").exists())
        self.assertEqual(self.host.app.operations, {})
        self.assertEqual(self.host.operation(params)["result"]["result"]["copied"], 1)


@NO_SHELL_NODE
class GlobalPrefixTest(unittest.TestCase):
    """An instance discovery attached from a Unix Node.js prefix where dsh was installed with ``npm -g``."""

    def setUp(self) -> None:
        self.directory = Path(tempfile.mkdtemp())
        self.prefix = self.directory / "nodejs"
        fake_node(self.prefix / "bin" / "node", "24.11.0")
        package = self.prefix / "lib" / "node_modules" / "@deepseek-ai" / "dsh"
        package.mkdir(parents=True)
        (package / "package.json").write_text(json.dumps({"name": "@deepseek-ai/dsh", "version": "0.2.1"}))
        npm = self.prefix / "lib" / "node_modules" / "npm" / "bin" / "npm-cli.js"
        npm.parent.mkdir(parents=True)
        npm.touch()
        # What the Unix signature attaches: `core` the prefix, `node` its bin, both external.
        self.instance = instance(self.prefix, self.prefix / "bin", True, True, GLOBAL_TYPE_ID)
        self.host = FakeHost(self.directory / "data", self.prefix, self.directory, self.instance)

    def tearDown(self) -> None:
        self.host.close()
        shutil.rmtree(self.directory, ignore_errors=True)

    def plan(self, kind: str, values: dict[str, Any]) -> list[dict[str, Any]]:
        params = {"type": GLOBAL_TYPE_ID, "kind": kind, "values": values, "instance": self.instance}
        return self.host.request("provider.installPlan", params)["result"]["steps"]

    def test_update_install_and_reinstall_never_take_over_the_global_prefix(self):
        for kind in ("update", "install", "reinstall"):
            step, verify = self.plan(kind, {"version": "0.2.2"})
            self.assertEqual(
                step["command"][:5],
                [
                    "{component.core}/bin/node",
                    "{component.core}/lib/node_modules/npm/bin/npm-cli.js",
                    "install",
                    "--verbose",
                    "--global",
                ],
            )
            # Named update, install and reinstall all pin the explicitly chosen release.
            self.assertEqual(step["command"][-1], "@deepseek-ai/dsh@0.2.2")
            self.assertEqual(verify["command"][-3:], ["{component.core}/lib", "0.2.2", "24.11.0"])
        self.host.settings = {"trackPreviews": False}
        step, verify = self.plan("update", {})
        self.assertEqual(step["command"][-1], "@deepseek-ai/dsh@0.3.0")
        self.assertEqual(verify["command"][-3:], ["{component.core}/lib", "0.3.0", "24.11.0"])
        self.assertFalse(any("index.json" in url for url in self.host.fetched))

    def test_attached_instance_keeps_the_user_environment_and_cannot_copy(self):
        status = self.host.request(
            "ui.frame.call", {"frame": "configuration", "method": "status", "context": {"instanceId": "dsh-1"}}
        )["result"]
        self.assertEqual(status["installed"], "0.2.1")
        self.assertEqual(status["nodeSource"], "prefix")
        self.assertIsNone(status["homePath"])
        self.assertIsNone(status["agentsPath"])
        params = {"type": GLOBAL_TYPE_ID, "instance": self.instance}
        self.assertIn("error", self.host.request("provider.manage.copy-user-home", params))
        self.assertIn("error", self.host.request("provider.checkUpdate", params))
        cmd = self.host.request("provider.launchPlan", {**params, "role": "web", "port": 4000, "values": {}})["result"]
        self.assertIn("{component.core}/bin/node", cmd["argv"])
        self.assertEqual(cmd["env"], {})
