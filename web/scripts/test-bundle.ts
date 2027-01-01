import { expect } from "bun:test";
import * as vue from "vue";
import { readFile } from "node:fs/promises";
import type { ExtensionApi, ExtensionSlotContribution } from "@hanafubuki/extension-sdk";
const source = await readFile(new URL("../../dist/index.js", import.meta.url), "utf8");
expect(source).not.toMatch(/(?:from\s*|import\s*)["'](?:vue|@hanafubuki\/extension-sdk)/);
expect(source).toContain("__hanafubukiRuntime");
expect(source).not.toContain("vue/dist");
const stub = vue.defineComponent({ render: () => vue.h("div") });
Object.assign(globalThis, {
  __hanafubukiRuntime: {
    vue,
    ui: Object.fromEntries(["SectionShell","InfoBar","RefreshButton","UpdateHint","VersionEntryList","AsyncRegion","PanelHeader","SettingsGroup","SettingsRow","SettingsSwitch","ExtensionIcon","SelectionDialog","ConfirmDialog","StatusBadge","BaseInput","useDeferredPresence"].map(name => [name,stub])),
    lucide: { History:stub, Settings2:stub, Box:stub },
  },
  document: { documentElement: { lang:"en" } },
  MutationObserver: class { observe(){} disconnect(){} },
});
const module = await import(new URL("../../dist/index.js", import.meta.url).href);
const slots: ExtensionSlotContribution[] = [];
const disposers: (()=>void)[] = [];
await module.default.activate({
  contribute:{slot:(value: ExtensionSlotContribution)=>{slots.push(value);return{dispose(){}};}},
  onDispose:(fn:()=>void)=>{disposers.push(fn);return{dispose(){}};},
} as unknown as ExtensionApi);
expect(slots).toHaveLength(5);
expect(slots.find(x=>x.slot==="management:overview")).toMatchObject({types:["io.github.licyk.deepseek-harness:dsh","io.github.licyk.deepseek-harness:dsh-global"]});
expect(slots.find(x=>x.slot==="management:sections")).toMatchObject({title:"Versions",group:"basics",types:["io.github.licyk.deepseek-harness:dsh","io.github.licyk.deepseek-harness:dsh-global"]});
expect(slots.find(x=>x.slot==="settings:sections")).toMatchObject({ title:"DeepSeek Harness",order:10 });
disposers.forEach(fn=>fn());
console.log("Production ESM loaded through the shared native runtime; 5 slots verified.");
