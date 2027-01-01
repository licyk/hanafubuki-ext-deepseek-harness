import { describe, test, expect } from "bun:test";
import { manager } from "../src/shared/manager";

const installed = "1.0.0-rc.7";
const status = { installed, nodeSource: "managed", running: false, identity: "instance-identity", revision: 1 };
const catalog = {
  latest: "1.0.0",
  hasUpdate: true,
  rows: [
    { version: "2.0.0-rc.1" },
    { version: "1.0.0" },
    { version: "0.8.0", disabled: "unsupported" },
  ],
};
function setup(
  id: "versions" | "node" | "configuration",
  options: { source?: string; running?: boolean } = {},
) {
  const requests: unknown[] = [];
  const changes: unknown[] = [];
  const client = {
    async call<T>(name: string, params?: unknown): Promise<T> {
      requests.push([name, params]);
      return (
        name === "status"
          ? {
              ...status,
              nodeSource: options.source ?? status.nodeSource,
              running: options.running ?? false,
            }
          : catalog
      ) as T;
    },
    // The host's snapshot layer lives in the host; the page sees the answer.
    async read<T>(name: string, params?: unknown, _options?: unknown): Promise<T> {
      requests.push([name, params]);
      return (
        name === "status"
          ? {
              ...status,
              nodeSource: options.source ?? status.nodeSource,
              running: options.running ?? false,
            }
          : catalog
      ) as T;
    },
    async updateInstance(values: unknown, mode?: string) {
      changes.push([values, mode]);
    },
    async cancelCopy() { return false; },
    async openSettings(path: string) {
      requests.push(path);
    },
  };
  return { client, page: manager(id, client), requests, changes };
}

describe("instance version actions", () => {
  test("only the current stable candidate can start an unpinned update", async () => {
    const { page, changes } = setup("versions");
    await page.refresh(true);
    await page.change("2.0.0-rc.1", true);
    await page.change("0.8.0");
    expect(changes).toBeEmpty();
    await page.change("1.0.0", true);
    await page.change("1.0.0", true);
    // The upgrade names the target, so a catalogue drift between the check
    // and the click cannot choose a different release.
    expect(changes).toEqual([[{ version: "1.0.0" }, "update"]]);
    // The running task holds further switches until the install ends.
    await page.change("2.0.0-rc.1");
    expect(changes).toHaveLength(1);
    page.taskRunning = false;
    await page.change("2.0.0-rc.1");
    expect(changes).toEqual([
      [{ version: "1.0.0" }, "update"],
      [{ version: "2.0.0-rc.1" }, "update"],
    ]);
    expect(page.status?.installed).toBe(installed);
  });
  test("a declined preview change leaves the version alone and can be retried", async () => {
    const { page, client, changes } = setup("versions");
    await page.refresh();
    const confirm = client.updateInstance;
    client.updateInstance = async () => {
      throw new Error("declined");
    };
    await page.change("2.0.0-rc.1");
    expect(page.actionError).toBe("declined");
    expect(page.status?.installed).toBe(installed);
    expect(page.busy).toBe(false);
    // A declined or failed request says so in the section; a started one is
    // the host's task, and the page only follows the data.
    client.updateInstance = confirm;
    await page.change("2.0.0-rc.1");
    expect(changes).toEqual([[{ version: "2.0.0-rc.1" }, "update"]]);
    expect(page.actionError).toBe("");
  });
  test("Node changes pin the installed dsh including previews", async () => {
    for (const nodeVersion of ["", "lts", "latest", "1.0.0"]) {
      const { page, changes } = setup("node");
      await page.refresh();
      await page.change(nodeVersion);
      expect(changes).toEqual([
        [{ version: installed, nodeVersion }, "update"],
      ]);
    }
    for (const options of [
      { source: "prefix" },
      { source: "own" },
      { running: true },
    ]) {
      const { page, changes } = setup("node", options);
      await page.refresh();
      await page.change("lts");
      expect(changes).toBeEmpty();
    }
  });
  test("status is visible before the index; a disconnected request cannot replace a fresh list", async () => {
    const { page, client, changes, requests } = setup("node");
    const original = client.read;
    let release!: () => void;
    const pending = new Promise<void>((resolve) => (release = resolve));
    client.read = async <T>(name: string, params?: unknown, options?: unknown) => {
      if (name === "nodes") {
        await pending;
        return { rows: [] } as T;
      }
      return original<T>(name, params, options);
    };
    const old = page.refresh();
    await Bun.sleep(0);
    expect(page.status?.installed).toBe(installed);
    expect(page.loading).toBe(true);
    page.disconnect("offline");
    await page.change("lts");
    expect(changes).toBeEmpty();
    client.read = original;
    await page.refresh(true);
    release();
    await old;
    expect(page.catalog?.rows).toEqual(catalog.rows);
    expect(page.error).toBe("");
    expect(requests.at(-1)).toEqual(["nodes", { refresh: true }]);
  });
  test("configuration requests its declared operation and displays the returned notice", async () => {
    const { page, requests, client } = setup("configuration");
    await page.refresh();
    await page.copy({ identity: status.identity, revision: status.revision });
    expect(requests).toEqual([["status", undefined]]);
    page.status!.canCopyHome = true;
    client.call = async <T>(name: string, params?: unknown) => {
      requests.push([name, params]);
      return { notice: "Import submitted" } as T;
    };
    await page.copy({ identity: status.identity, revision: status.revision });
    expect(requests.at(-1)).toEqual(["copy-user-home", { identity: status.identity, revision: status.revision }]);
    const count = requests.length;
    page.status!.revision = 2;
    await page.copy({ identity: status.identity, revision: status.revision });
    expect(requests).toHaveLength(count);
    expect(page.copyNotice).toBe("Import submitted");
  });
  test("configuration opens extension settings without changing management sections", async () => {
    const { page, requests } = setup("configuration");
    await page.refresh();
    await page.settings();
    expect(requests).toEqual([
      ["status", undefined],
      "extension:io.github.licyk.deepseek-harness",
    ]);
  });
});
