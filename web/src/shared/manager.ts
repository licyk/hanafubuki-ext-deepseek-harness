import { reactive, shallowRef } from "vue";
import type * as Frame from "@hanafubuki/extension-sdk/frame";
import type { PageId } from "../app/pages";
import type { Status, Catalog } from "./contracts";
import { translate, message, type Key } from "./text";

type Client = Pick<
  typeof Frame,
  "call" | "read" | "updateInstance" | "openSettings" | "openManagementSection"
>;
const extension = "extension:io.github.licyk.deepseek-harness";

export function manager(id: PageId, client: Client) {
  let generation = 0;
  // A started switch is the host's reinstall task: the section's corner is
  // the host's own task strip, which shows its progress, its completion and
  // its failure, and opens the task's log on a click. What the frame follows
  // is only the data, so the installed badge lands on the new release.
  let follow: ReturnType<typeof setInterval> | null = null;

  function stopFollowing() {
    if (follow) clearInterval(follow);
    follow = null;
  }

  const page = reactive({
    id,
    locale: "en",
    compact: false,
    loading: true,
    busy: false,
    error: "",
    actionError: "",
    status: shallowRef<Status | null>(null),
    catalog: shallowRef<Catalog | null>(null),
    t: (key: Key, value?: string): string => translate(page.locale, key, value),
    /**
     * Refreshes until the status answers, stopping at the first sign of the
     * change; a quiet counterpart of the host's task card, which carries the
     * progress and the failure for the user.
     */
    watch(targetVersion: string | null, targetNode: string | null) {
      stopFollowing();
      let tries = 0;
      follow = setInterval(() => {
        tries += 1;
        if (tries > 150) {
          stopFollowing();
          return;
        }
        void (async () => {
          try {
            const state = await client.call<Status>("status", { refresh: true });
            if (state.installed === targetVersion && state.node === targetNode) {
              stopFollowing();
              void page.refresh(true);
            }
          } catch {
            /* The backend answers between tasks; the next tick tries again. */
          }
        })();
      }, 2_000);
    },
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
      stopFollowing();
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
        follow ||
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
        // The switch is one click on a version the page already showed, and
        // the section follows it from the corner stack; the host's
        // reinstall confirmation would ask about it a second time.
        await client.updateInstance(values, automatic ? "update" : "reinstall", {
          confirm: false,
        });
        page.watch(
          id === "node" ? status.installed : values.version || null,
          id === "node" ? value : status.node,
        );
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
