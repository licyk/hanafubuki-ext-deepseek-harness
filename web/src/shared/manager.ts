import { reactive, ref, shallowRef } from "vue";
import type { CornerStatusEntry } from "@hanafubuki/extension-sdk/ui";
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
  let poll: ReturnType<typeof setInterval> | null = null;
  let watching: { since: number; version: string | null; nodeVersion: string | null } | null = null;

  /** Stops the follow-up polls; the switch ended or the page left. */
  function stopWatching() {
    if (poll) clearInterval(poll);
    poll = null;
    watching = null;
  }

  const page = reactive({
    id,
    locale: "en",
    compact: false,
    loading: true,
    busy: false,
    error: "",
    status: shallowRef<Status | null>(null),
    catalog: shallowRef<Catalog | null>(null),
    cards: ref<CornerStatusEntry[]>([]),
    t: (key: Key, value?: string): string => translate(page.locale, key, value),
    /**
     * Follows a started switch by re-reading the status: the host's task runs
     * outside this frame, so its progress stream is not reachable here. The
     * card flips to success when the status reports the target, and to a
     * failure that stays until dismissed after five minutes without it.
     */
    watch(targetVersion: string | null, targetNode: string | null) {
      stopWatching();
      watching = { since: Date.now(), version: targetVersion, nodeVersion: targetNode };
      page.cards = [
        {
          id: "switch",
          kind: "progress",
          label: page.t("switching"),
          message: page.t("switchingDetail"),
          progress: null,
          dismissible: false,
        },
      ];
      poll = setInterval(async () => {
        if (!watching) return;
        try {
          // Past the section's status cache: a poll exists to see the change.
          const state = await client.call<Status>("status", { refresh: true });
          if (!watching) return;
          if (state.installed === watching.version && state.node === watching.nodeVersion) {
            stopWatching();
            // The list's installed badge follows the fresh catalogue, not
            // the rows the page loaded before the task ran.
            void page.refresh(true);
            page.cards = [
              {
                id: "switch",
                kind: "success",
                label: page.t("switching"),
                message: page.t("switchDone"),
                dismissible: true,
                lifetime: "linger",
              },
            ];
          } else if (Date.now() - watching.since > 300_000) {
            stopWatching();
            page.cards = [
              {
                id: "switch",
                kind: "failure",
                label: page.t("switching"),
                message: page.t("switchStuck"),
                dismissible: true,
              },
            ];
          }
        } catch {
          /* The backend blips between tasks; the next tick answers. */
        }
      }, 2_000);
    },
    dismiss(id: string) {
      page.cards = page.cards.filter((card) => card.id !== id);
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
      stopWatching();
      page.loading = false;
      page.error = reason || page.t("unavailable");
    },
    async act(action: () => Promise<void>) {
      if (page.busy) return;
      page.busy = true;
      stopWatching();
      try {
        await action();
      } catch (error) {
        page.cards = [
          {
            id: "action",
            kind: "failure",
            label: page.t("actionFailed"),
            message: message(error),
            dismissible: true,
          },
        ];
      } finally {
        page.busy = false;
      }
    },
    change(value: string, automatic = false) {
      const status = page.status;
      if (
        !status ||
        status.running ||
        watching ||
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
