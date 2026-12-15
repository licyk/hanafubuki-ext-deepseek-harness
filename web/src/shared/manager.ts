import { reactive, shallowRef } from "vue";
import type * as Frame from "@hanafubuki/extension-sdk/frame";
import type { PageId } from "../app/pages";
import type { Status, Catalog } from "./contracts";
import { translate, message, type Key } from "./text";

type Client = Pick<
  typeof Frame,
  "call" | "updateInstance" | "openSettings" | "openManagementSection"
>;
const extension = "extension:io.github.licyk.deepseek-harness";

export function manager(id: PageId, client: Client) {
  let generation = 0;
  const page = reactive({
    id,
    locale: "en",
    compact: false,
    loading: true,
    busy: false,
    error: "",
    actionError: "",
    submitted: false,
    status: shallowRef<Status | null>(null),
    catalog: shallowRef<Catalog | null>(null),
    t: (key: Key, value?: string): string => translate(page.locale, key, value),
    async refresh(force = false) {
      const sequence = ++generation;
      page.loading = true;
      page.error = "";
      page.actionError = "";
      page.submitted = false;
      try {
        const state = await client.call<Status>("status");
        if (sequence !== generation) return;
        page.status = state;
        if (id === "configuration") return;
        const catalog = await client.call<Catalog>(
          id === "node" ? "nodes" : "versions",
          { refresh: force },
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
      if (
        !status ||
        status.running ||
        page.submitted ||
        page.error ||
        page.loading
      )
        return;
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
      const values =
        id === "node"
          ? { version: status.installed, nodeVersion: value }
          : { version: automatic ? "" : value };
      return page.act(async () => {
        await client.updateInstance(values, automatic ? "update" : "reinstall");
        page.submitted = true;
      });
    },
    settings() {
      return page.act(() => client.openSettings(extension));
    },
    copy() {
      return page.act(() =>
        client.openManagementSection(extension + ":operations"),
      );
    },
  });
  return page;
}
export type Page = ReturnType<typeof manager>;
