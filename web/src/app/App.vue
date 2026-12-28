<script setup lang="ts">
import { onScopeDispose } from "vue";
import * as frame from "@hanafubuki/extension-sdk/frame";
import { AsyncRegion, InfoBar } from "@hanafubuki/extension-sdk/ui";
import { currentPage } from "./pages";
import { manager } from "../shared/manager";
import Versions from "../features/versions/Versions.vue";
import NodeRuntime from "../features/node/NodeRuntime.vue";
import Configuration from "../features/configuration/Configuration.vue";

const page = manager(currentPage(), frame);
page.locale = frame.locale() || "en";
let ready = false;
let connected = true;
const reload = (force = false) => {
  if (ready && connected) void page.refresh(force);
};
const off = [
  // A switch or update the section started, or one Maintenance started while
  // the section was open, ends: the lists and the status follow the fresh read.
  frame.onInstanceInstallFinished(() => {
    page.taskRunning = false;
    reload(true);
  }),
  frame.onLocale((locale) => {
    if (page.locale !== locale) {
      page.locale = locale;
      reload();
    }
  }),
  frame.onBackend((state) => {
    const wasConnected = connected;
    connected = state.state === "active";
    if (!connected) page.disconnect(state.reason);
    else if (!wasConnected) reload();
  }),
  frame.onSettings(() => reload()),
  frame.onLayout(
    (box) => (page.compact = box.density === "compact" || box.width < 460),
  ),
  frame.onLayoutReady(() => {
    ready = true;
    reload();
  }),
];
onScopeDispose(() => {
  off.forEach((fn) => fn());
  page.disconnect();
});
frame.ready();
</script>
<template>
  <main :class="{ compact: page.compact }" :aria-busy="page.loading">
    <AsyncRegion
      :state="page.status ? 'ready' : page.error ? 'error' : 'loading'"
      :loading-text="page.t('loading')"
    >
      <template #error
        ><InfoBar severity="error" :message="page.error"
          ><template #action
            ><button type="button" class="btn" @click="reload(true)">
              {{ page.t("retry") }}
            </button></template
          ></InfoBar
        ></template
      >
      <div v-if="page.status" class="stack">
        <Versions v-if="page.id === 'versions'" :page="page" />
        <NodeRuntime
          v-else-if="page.id === 'node'"
          :page="page"
          :status="page.status"
        />
        <Configuration v-else :page="page" :status="page.status" />
      </div>
    </AsyncRegion>
  </main>
</template>
