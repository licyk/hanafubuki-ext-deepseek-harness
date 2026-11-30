<script setup lang="ts">
// Configuration: where dsh keeps its homes, which of them this instance uses,
// and the copy of the user's own into it. The registry and the Node.js mirror
// are the extension's Settings fields, named here so a reader looking for them
// knows where they are; this section changes none of them.
import { computed } from "vue";
import { DescriptionList, InfoBar, ProgressBar, ScrollRegion } from "@hanafubuki/extension-sdk/ui";

import { useVersionPage } from "../composables/useVersionPage";

const page = useVersionPage();

const status = computed(() => page.status.value);

const facts = computed(() => {
  const found = status.value;
  return [
    {
      label: page.t("home"),
      value: found?.homePath ?? page.t("homeUser"),
    },
    {
      label: page.t("paths"),
      value: found?.nodePath ?? "—",
    },
    {
      label: page.t("registry"),
      value: page.status.value?.registry ?? "—",
    },
  ];
});

const blocked = computed(() => page.busy.value || status.value?.running === true);
</script>

<template>
  <section class="section">
    <!-- The one region this section scrolls: what it reports, at the height left over. -->
    <ScrollRegion>
      <div class="stack">
        <DescriptionList :rows="facts" />

        <p v-if="status?.homePath" class="note">{{ page.t("homeHint") }}</p>
        <p class="note">{{ page.t("settingsHint") }}</p>

        <div v-if="status?.canCopyHome" class="actions">
          <button type="button" class="btn" :disabled="blocked || status.copying" @click="page.copyHome()">
            {{ page.t("copyHome") }}
          </button>
        </div>
        <ProgressBar v-if="status?.copying" :value="null" :label="page.t('copyHome')" />
        <InfoBar
          :open="Boolean(status?.canCopyHome)"
          severity="info"
          :message="page.t('copyHomeHint')"
        />
      </div>
    </ScrollRegion>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  flex-direction: column;
  min-height: 0;
}

/* The one region, sized from the window rather than the frame. */
.section :deep(.manage-scroll-region) {
  height: clamp(240px, calc(var(--frame-window-height) - 120px), 900px);
  min-height: 0;
  flex: 0 0 auto;
}

.stack {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.note {
  margin: 0;
  color: var(--text-secondary);
  font: var(--type-caption);
  overflow-wrap: anywhere;
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
</style>
