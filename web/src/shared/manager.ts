import { reactive, shallowRef } from "vue";
import type { Client } from "./client";
import type { PageId } from "../app/pages";
import type { Status, Catalog } from "./contracts";
import { translate, message, type Key } from "./text";

const extension = "extension:io.github.licyk.deepseek-harness";

export function manager(id: PageId, client: Client) {
  let generation = 0;
  // From a started switch until the host reports the install ended, so a
  // second press cannot start another one over the running task.
  let taskRunning = false;
  // A started switch is the host's reinstall task: the section's corner is
  // the host's own task strip, which shows its progress, its completion and
  // its failure, and opens the task's log on a click. The host tells the
  // frame when any of those ends, so the installed badge lands on the new
  // release without the page guessing at a pace to poll.
  const page = reactive({
    id,
    locale: "en",
    compact: false,
    loading: true,
    busy: false,
    error: "",
    actionError: "",
    copyNotice: "",
    copying: false,
    cancelling: false,
    taskRunning: false,
    status: shallowRef<Status | null>(null),
    catalog: shallowRef<Catalog | null>(null),
    t: (key: Key, value?: string): string => translate(page.locale, key, value),
    async refresh(force = false) {
      const sequence = ++generation;
      page.loading = true;
      page.error = "";
      try {
        // The status and the catalogues are independent of the frame, so the
        // host's snapshot serves them to every section of the instance: a
        // section reopened within the freshness window answers from it
        // instead of probing the runtime and the registries again.
        const state = await client.read<Status>("status", undefined, {
          shared: true,
          refresh: force,
        });
        if (sequence !== generation) return;
        page.status = state;
        if (id === "configuration") return;
        const catalog = await client.read<Catalog>(
          id === "node" ? "nodes" : "versions",
          { refresh: force },
          { shared: true, refresh: force },
        );
        if (sequence === generation) page.catalog = catalog;
      } catch (error) {
        if (sequence === generation) page.error = message(error);
      } finally {
        if (sequence === generation) page.loading = false;
      }
    },
    disconnect(reason?: string | null) {
      generation++;
      page.loading = false;
      page.error = reason || page.t("unavailable");
    },
    async act(action: () => Promise<void>) {
      if (page.busy) return;
      page.busy = true;
      page.actionError = "";
      try {
        await action();
      } catch (error) {
        page.actionError = message(error);
      } finally {
        page.busy = false;
      }
    },
    change(value: string, automatic = false) {
      const status = page.status;
      if (!status || status.running || page.taskRunning || page.error || page.loading) return;
      if (
        id === "node" &&
        (status.nodeSource !== "managed" || !status.installed)
      )
        return;
      if (id === "configuration") return;
      const row = page.catalog?.rows.find((r) => r.version === value);
      if (
        row?.disabled ||
        (!row && !(id === "node" && ["", "lts", "latest"].includes(value)))
      )
        return;
      if (
        automatic &&
        (!page.catalog?.hasUpdate || page.catalog.latest !== value)
      )
        return;
      // Node.js and dsh both move under the update operation: the instance is
      // ready, its type offers one, and an update that fails or is cancelled
      // restores the previous state instead of marking the install failed.
      const mode = "update";
      const values =
        id === "node"
          ? { version: status.installed, nodeVersion: value }
          : { version: value };
      return page.act(async () => {
        // The switch is one click on a version the page already showed, and
        // the host's reinstall confirmation would ask about it a second time.
        page.taskRunning = true;
        try {
          await client.updateInstance(values, mode, { confirm: false });
        } catch (cause) {
          page.taskRunning = false;
          throw cause;
        }
      });
    },
    copy(expected: { identity: string; revision: number }) {
      if (id !== "configuration" || !page.status?.canCopyHome || page.error || page.loading) return;
      const { identity, revision } = expected;
      if (identity !== page.status.identity || revision !== page.status.revision) return;
      return page.act(async () => {
        page.copyNotice = "";
        page.copying = true;
        try {
          const result = await client.call<{ notice: string | null }>("copy-user-home", { identity, revision });
          page.copyNotice = result.notice ?? "";
        } finally { page.copying = false; page.cancelling = false; }
      });
    },
    async cancelCopy() {
      if (!page.copying || page.cancelling) return;
      page.cancelling = true;
      try {
        if (!await client.cancelCopy() && page.copying) page.cancelling = false;
      } catch (error) {
        if (page.copying) { page.actionError = message(error); page.cancelling = false; }
      }
    },
    settings() {
      return page.act(() => client.openSettings(extension));
    },
  });
  return page;
}
export type Page = ReturnType<typeof manager>;
