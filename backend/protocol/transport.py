"""V2 native HTTP provider. A secret capability is used only for the host's
unauthenticated provider wire, while the independent UI RPC requires bearer.
"""

from __future__ import annotations

import hmac
import json
import secrets
from pathlib import Path
from threading import Event, Lock, Thread
from time import monotonic

from hanafubuki_sdk import ExtensionApp

from configuration import home
from protocol.context import GLOBAL_TYPE_ID, TYPE_ID, TYPES, components, project
from protocol.errors import REQUEST_FAILED, RpcError

MAX_BODY = 128 * 1024
ROOT = Path(__file__).resolve().parents[2]


def descriptor(name, isolated=True):
    value = json.loads((ROOT / "types" / f"{name}.json").read_text(encoding="utf-8"))
    if name == "dsh" and not isolated:
        value["environment"]["vars"].pop("DSH_HOME", None)
    return value


def location(instance, type_id, known):
    if not isinstance(instance, dict) or not isinstance(instance.get("components"), dict):
        raise ValueError("Invalid instance location")
    root = instance.get("root")
    if not isinstance(root, str) or not Path(root).is_absolute():
        raise ValueError("Invalid instance root")
    root_path = Path(root).resolve()
    result = {"id": instance.get("id"), "path": root, "type": type_id, "components": {}}
    recorded = known.get(instance.get("id"))
    if recorded and (recorded["type"] != type_id or Path(recorded["path"]).resolve() != root_path):
        raise ValueError("Instance location changed")
    for component in ("core", "node"):
        value = instance["components"].get(component, {}).get("path")
        if not isinstance(value, str) or not Path(value).is_absolute():
            raise ValueError("Invalid component location")
        path = Path(value).resolve()
        entry = recorded.get("components", {}).get(component, {}) if recorded else {}
        if entry and Path(entry.get("path", "")).resolve() == path:
            external = entry.get("external", False)
        elif type_id == GLOBAL_TYPE_ID:
            external = True
            if not path.is_relative_to(root_path):
                raise ValueError("Invalid global prefix")
        else:
            # The released provider wire omits ownership. An unrecorded,
            # non-default component can never be treated as ours to replace.
            external = path != root_path / component
            if component == "core" and external:
                raise ValueError("Invalid managed core location")
        result["components"][component] = {"path": value, "external": external}
    return result


class ProviderApp(ExtensionApp):
    def __init__(self, host, backend):
        super().__init__(host)
        if not host.host_token:
            raise RuntimeError("Host authentication is unavailable")
        self.backend = backend
        self.capability = secrets.token_urlsafe(32)
        self.port = 0
        self.isolated = None
        self.registration_lock = Lock()
        self.operation_lock = Lock()
        self.operations = {}
        self.pending_cancel = {}
        self.stopping = Event()
        self.known = {}

    def register(self):
        with self.registration_lock:
            isolated = self.host.get_settings().get("useInstanceHome", True) is not False
            for name in ("dsh", "dsh-global"):
                if self.isolated is None or (name == "dsh" and self.isolated != isolated):
                    self.host.register_instance_type(
                        {
                            "id": name,
                            "descriptor": descriptor(name, isolated),
                            "preview": "images/preview.png",
                            "providerUrl": f"http://127.0.0.1:{self.port}/{self.capability}",
                        }
                    )
            self.isolated = isolated

    def refresh_locations(self):
        self.known = {p["id"]: p for s in self.host.instances_list() if (p := project(s))["type"] in TYPES}

    def watch(self):
        while not self.stopping.wait(2):
            try:
                self.register()
                self.refresh_locations()
            except (RuntimeError, ValueError, OSError, TypeError):
                pass

    def provider(self, hook, data):
        if not isinstance(data, dict) or data.get("typeId") not in TYPES:
            raise ValueError("Unknown instance type")
        backend, host, type_id = self.backend, self.host, data["typeId"]
        if hook in ("operation", "operation_cancel"):
            if type_id != TYPE_ID or data.get("operation") != "copy-user-home":
                raise ValueError("Unknown configuration operation")
            task_id = data.get("taskId")
            if not isinstance(task_id, str) or not task_id or len(task_id) > 1024:
                raise ValueError("Invalid operation identity")
            if hook == "operation_cancel":
                # Cancellation may reach this server before the operation request.
                with self.operation_lock:
                    active = self.operations.get(task_id)
                    if active is not None:
                        active[0].set()
                    else:
                        now = monotonic()
                        self.pending_cancel = {k: t for k, t in self.pending_cancel.items() if now - t < 120}
                        if len(self.pending_cancel) >= 256:
                            self.pending_cancel.pop(next(iter(self.pending_cancel)))
                        self.pending_cancel[task_id] = now
                return {"ok": True}
            return self.copy_operation(task_id, data)
        instance = data.get("instance")
        values = data.get("values", {})
        if not isinstance(values, dict):
            raise TypeError("Invalid provider values")
        if instance is not None:
            instance = location(instance, type_id, self.known)
        if hook == "validate_spec":
            return backend.validate_spec(host, type_id, values, instance)
        if hook == "install_options":
            return backend.install_options(host, type_id, data["source"], values, instance, data.get("refresh", False))
        if instance is None:
            raise ValueError("Missing instance location")
        if hook == "install_plan":
            kind = data["kind"]
            if kind not in ("install", "update", "reinstall"):
                raise ValueError("Unknown installation operation")
            return backend.install_plan(
                host, type_id, kind, values, instance, recreate_components=data.get("recreateComponents")
            )
        if hook == "launch_check":
            return None
        if hook == "launch_options":
            return {}
        if hook == "argument_profile":
            return {"catalog": {}, "defaults": [], "issues": {}}
        if hook == "launch_plan":
            return backend.launch_plan(
                host, type_id, data["role"], data["port"], values, instance, launch_values=data.get("launchValues", {})
            )
        if hook == "check_update":
            return backend.check_update(host, type_id, values, instance)
        raise ValueError("Unknown provider hook")

    def copy_operation(self, task_id, data):
        # The host owns the lifecycle lease and Task Center entry. No direct
        # UI RPC may mutate instance files; call the checks again after lock
        # acquisition to reject a stale snapshot supplied by the coordinator.
        deadline = monotonic() + 85  # Leave headroom for the host's 120s HTTP timeout.
        wire = data.get("instance")
        values = data.get("values")
        if not isinstance(wire, dict) or not isinstance(values, dict):
            raise ValueError("Invalid operation parameters")
        instance_id, request_id = wire.get("id"), values.get("requestId")
        if not isinstance(instance_id, str) or not instance_id:
            raise ValueError("Invalid instance identity")
        if not isinstance(request_id, str) or not request_id or len(request_id) > 128:
            raise ValueError("Invalid request identity")
        cancel = Event()
        with self.operation_lock:
            if task_id in self.operations:
                raise ValueError("Duplicate operation")
            self.operations[task_id] = (cancel, instance_id, request_id)
            previous = self.pending_cancel.pop(task_id, None)
            if previous is not None and monotonic() - previous < 120:
                cancel.set()

        def check():
            if cancel.is_set() or self.stopping.is_set():
                raise home.CopyInterrupted("Configuration import cancelled; completed files retained")
            if monotonic() >= deadline:
                raise home.CopyInterrupted("Configuration import reached its time limit; retry to copy remaining files")

        try:
            check()
            ctx = self.backend.context(self.host)
            check()
            instance = ctx.instance(instance_id)
            if (
                not isinstance(values.get("expectedInstanceIdentity"), str)
                or not values["expectedInstanceIdentity"]
                or type(values.get("expectedConfigRevision")) is not int
                or values.get("expectedTypeId") != TYPE_ID
                or values["expectedInstanceIdentity"] != instance["identity"]
                or values["expectedConfigRevision"] != instance["revision"]
                or instance["type"] != TYPE_ID
                or instance["lifecycle"] != "ready"
            ):
                raise RpcError(REQUEST_FAILED, "Instance changed; stop and reload before copying")
            check()
            verified = location(wire, TYPE_ID, {instance_id: instance})
            parts = components(instance)
            root = Path(instance["path"])
            if (
                not root.is_absolute()
                or not root.is_dir()
                or home.linked(root)
                or root.resolve() != root.absolute()
                or parts.core.external
                or not parts.core.path.is_absolute()
                or any(
                    Path(verified["components"][part]["path"]).resolve()
                    != Path(instance["components"][part]["path"]).resolve()
                    for part in ("core", "node")
                )
            ):
                raise RpcError(REQUEST_FAILED, "Invalid managed instance directory")
            ctx.layout(TYPE_ID, parts)
            if not ctx.sources.settings.isolate:
                raise RpcError(REQUEST_FAILED, ctx.message("copyGlobal"))
            jobs = home.copies(root)
            if not jobs:
                raise RpcError(REQUEST_FAILED, ctx.message("copyNothing"))
            copied = skipped = 0
            for job in jobs:
                done, failed = home.copy_missing(job.source, job.target, check)
                copied += done
                skipped += failed
            check()
            return {
                "message": ctx.message("copyResult", copied=copied, skipped=skipped),
                "result": {"copied": copied, "skipped": skipped},
            }
        except home.CopyInterrupted as exc:
            raise RpcError(REQUEST_FAILED, str(exc)) from exc
        finally:
            with self.operation_lock:
                self.operations.pop(task_id, None)

    def ordinary_rpc(self, data):
        if not isinstance(data, dict) or not isinstance(data.get("payload"), dict):
            raise TypeError("Invalid request")
        method, payload = data.get("method"), data["payload"]
        host = self.host
        if method == "settings.apply":
            self.register()
            return {"isolated": self.isolated}
        instance_id = payload.get("instanceId")
        if not isinstance(instance_id, str) or not instance_id:
            raise ValueError("Missing instance identity")
        if method == "active-copy":
            # The synchronous host invocation returns its ID after completion.
            # A read-only correlation request lets the originating UI find its
            # still-active host operation and request cancellation through SDK.
            request_id = payload.get("requestId")
            if not isinstance(request_id, str) or not request_id:
                raise ValueError("Missing request identity")
            with self.operation_lock:
                task_id = next(
                    (
                        key
                        for key, (_, owner, request) in self.operations.items()
                        if owner == instance_id and request == request_id
                    ),
                    None,
                )
            return {"taskId": task_id}
        if method in ("status", "versions", "nodes", "checkUpdate"):
            frame = "node" if method == "nodes" else "versions"
            return self.backend.frame_call(host, frame, method, payload, {"instanceId": instance_id})
        if method == "overview":
            return self.backend.panel_query(host, "overview", "runtime", {"instanceId": instance_id})
        raise ValueError("Unknown request")

    def create_server(self, port=None):
        server = super().create_server(port)
        self.port = server.server_address[1]
        app = self
        base = server.RequestHandlerClass

        class Handler(base):
            def reply(self, status, value, cors=False):
                raw = json.dumps(value, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(raw)))
                if cors:
                    self.send_header("Access-Control-Allow-Origin", "*")
                    self.send_header("Access-Control-Allow-Headers", "authorization, content-type")
                    self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
                self.end_headers()
                self.wfile.write(raw)

            def valid_host(self):
                return self.headers.get("Host") == f"127.0.0.1:{app.port}"

            def do_OPTIONS(self):
                if self.valid_host() and self.path == "/rpc":
                    self.reply(200, {"ok": True}, cors=True)
                else:
                    self.reply(404, {"error": "Not found"})

            def do_GET(self):
                if self.valid_host() and self.path == "/health":
                    self.reply(200, {"ok": True, "extensionId": app.host.ext_id})
                else:
                    self.reply(404, {"error": "Not found"})

            def do_POST(self):
                prefix = "/" + app.capability + "/provider/"
                is_provider = self.path.startswith(prefix)
                rpc = self.path == "/rpc"
                if not self.valid_host() or not (rpc or is_provider):
                    self.reply(404, {"error": "Not found"})
                    return
                if rpc:
                    if not hmac.compare_digest(self.headers.get("Authorization", ""), "Bearer " + app.host.host_token):
                        self.reply(401, {"error": "Unauthorized"}, cors=True)
                        return
                elif self.headers.get("Origin") or any(
                    key.startswith("sec-fetch-") for key in (k.lower() for k in self.headers)
                ):
                    self.reply(403, {"error": "Provider calls require a native host client"})
                    return
                try:
                    if self.headers.get_content_type() != "application/json":
                        raise ValueError("JSON request required")
                    length = int(self.headers.get("Content-Length", "0"))
                    if not 0 < length <= MAX_BODY:
                        raise ValueError("Invalid request length")
                    self.connection.settimeout(15)
                    data = json.loads(self.rfile.read(length))
                    result = {"result": app.ordinary_rpc(data)} if rpc else app.provider(self.path[len(prefix) :], data)
                except (ValueError, KeyError, TypeError, OSError):
                    self.reply(400, {"error": "Invalid request"}, cors=rpc)
                    return
                except RpcError as exc:
                    self.reply(400, {"error": str(exc), "code": exc.code}, cors=rpc)
                    return
                except Exception:
                    self.reply(500, {"error": "DeepSeek Harness provider unavailable"}, cors=rpc)
                    return
                self.reply(200, result, cors=rpc)

            def log_message(self, _format, *args):
                pass

        server.RequestHandlerClass = Handler
        return server

    def run(self, port=None):
        server = self.create_server(port)
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        watcher = None
        try:
            self.register()
            self.refresh_locations()
            watcher = Thread(target=self.watch, daemon=True)
            watcher.start()
            while thread.is_alive():
                thread.join(1)
        finally:
            self.stopping.set()
            server.shutdown()
            server.server_close()
            if watcher:
                watcher.join(3)
            thread.join(3)
