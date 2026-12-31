import { defineConfig, type Plugin } from "vite";
import vue from "@vitejs/plugin-vue";
import * as hostVue from "vue";
import { hanafubukiExtension } from "@hanafubuki/extension-sdk/vite";

// Released host 0.5.0 loads ESM URLs directly without an import map. Bridge
// both dev and production imports to the renderer's actual Vue/UI runtime.
function sharedRuntime(): Plugin {
  const modules = {
    vue: {
      key: "vue",
      names: Object.keys(hostVue).filter(k => /^[A-Za-z_$][\w$]*$/.test(k) && k !== "default"),
    },
    "@hanafubuki/extension-sdk/ui": {
      key: "ui",
      names: ["InfoBar", "PanelHeader", "SettingsGroup", "SettingsRow", "SettingsSwitch", "BaseInput"],
    },
  };
  return {
    name: "dsh-shared-host-runtime",
    enforce: "pre",
    configResolved(config) {
      config.build.rollupOptions.external = () => false;
    },
    resolveId(id) { return Object.hasOwn(modules, id) ? "\0hf-runtime:" + id : undefined; },
    load(id) {
      if (!id.startsWith("\0hf-runtime:")) return;
      const spec = modules[id.slice("\0hf-runtime:".length) as keyof typeof modules];
      return `const mod = globalThis.__hanafubukiRuntime?.${spec.key};\nif (!mod) throw Error("Missing host runtime: ${spec.key}");\nexport const { ${spec.names.join(", ")} } = mod;\nexport default mod;`;
    },
  };
}

export default defineConfig({
  plugins: [sharedRuntime(), vue(), hanafubukiExtension({ manifest: "../extension.json" }) as unknown as Plugin],
  build: { outDir: "../dist", emptyOutDir: false },
});
