import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import type { Status } from "./contracts";
import Settings from "../Settings.vue";

export const TYPES = ["io.github.licyk.deepseek-harness:dsh", "io.github.licyk.deepseek-harness:dsh-global"];
interface Snapshot {
  instance: { id: string; configRevision: number };
  install: { type: string; instanceIdentity: string; spec: Record<string, unknown> };
  reinstallAction?: { state: string; reason?: string };
}
interface Operation { instanceId: string; operationId: string; phase: string; error?: string | null }
const ended = (phase: string) => ["completed", "failed", "cancelled"].includes(phase);
export interface Client {
  read<T>(method: string, params?: unknown, options?: unknown): Promise<T>;
  call<T>(method: string, params?: unknown): Promise<T>;
  updateInstance(values: Record<string, unknown>, mode: "update", options: {confirm: boolean}): Promise<unknown>;
  openSettings(path: string): Promise<void>;
}
export async function rpc<T>(api: ExtensionApi, method: string, payload: Record<string, unknown>): Promise<T> {
  const url = new URL(api.backend.url ?? "");
  if (url.protocol !== "http:" || url.hostname !== "127.0.0.1" || !url.port || url.username || url.password || url.pathname !== "/" || url.search || url.hash)
    throw Error("Invalid DSH backend origin");
  const token = api.meta.host?.bridgeToken;
  if (!token) throw Error("Host authentication unavailable");
  const response = await api.backend.fetch("/rpc", {
    method: "POST", headers: { "Content-Type": "application/json", Authorization: "Bearer " + token },
    body: JSON.stringify({ method, payload }), redirect: "error", cache: "no-store",
  });
  const reply = await response.json() as { result: T; error?: string };
  if (!response.ok || reply.error) throw Error(reply.error ?? "DSH backend unavailable");
  return reply.result;
}

export function instanceClient(api: ExtensionApi, instanceId: string, finish: (error?: string) => void) {
  let operation: string | null = null, disposed = false, polling = false;
  const snapshot = async () => {
    const current = await api.tauri.invoke<Snapshot>("get_webui_instance", { instanceId });
    if (current.instance.id !== instanceId || !TYPES.includes(current.install.type) || !current.install.instanceIdentity)
      throw Error("DeepSeek Harness instance unavailable");
    return current;
  };
  const running = async () => {
    const launches = await api.tauri.invoke<Operation[]>("list_instance_launches");
    if (!Array.isArray(launches)) throw Error("Cannot verify instance launch state");
    return launches.some(item => item.instanceId === instanceId && !ended(item.phase));
  };
  return {
    async read<T>(method: string, params?: unknown, _options?: unknown): Promise<T> {
      const result = await rpc<T>(api, method, { ...(typeof params === "object" && params ? params : {}), instanceId });
      if (method === "status") {
        const status = result as Status;
        status.running = status.running || await running();
      }
      return result;
    },
    async call<T>(method: string, params?: unknown): Promise<T> {
      if(method!=="copy-user-home") throw Error("Unknown extension action");
      const current = await snapshot();
      if (disposed || current.install.type !== TYPES[0] || await running() || current.reinstallAction?.state !== "available")
        throw Error("Stop the managed instance before copying configuration");
      return rpc<T>(api,method, {instanceId, identity:current.install.instanceIdentity, revision:current.instance.configRevision,stopped:true});
    },
    async updateInstance(values: Record<string,unknown>, _mode:"update", _options:{confirm:boolean}) {
      const current = await snapshot();
      if (disposed || current.reinstallAction?.state !== "available" || await running())
        throw Error(current.reinstallAction?.reason ?? "Stop the instance before switching versions");
      if (disposed || operation) throw Error("An update is already active");
      const next = await api.tauri.invoke<Operation>("start_instance_reinstall", { request: {
        instanceId, expectedInstanceIdentity: current.install.instanceIdentity, expectedConfigRevision: current.instance.configRevision,
        mode:"update", recreateComponents: [], spec: {...current.install.spec,...values},
      }});
      operation = next.operationId;
      return operation;
    },
    async openSettings(_path:string) { await api.ui.openDialog({ title:"DeepSeek Harness", component:Settings, props:{api} }); },
    async poll() {
      if(!operation || polling || disposed) return;
      polling=true;
      try {
        const next=await api.tauri.invoke<Operation>("get_instance_install",{operationId:operation});
        if(!disposed&&ended(next.phase)){operation=null; finish(next.phase==="completed"?undefined:next.error??next.phase);}
      } catch { /* Keep accepted task locked until authoritative completion. */ }
      finally{polling=false;}
    },
    dispose(){disposed=true;},
  };
}
