<script setup lang="ts">
// Node.js: which one the instance runs, which version its install values ask
// for, and whether an update would move it. This section reports; it does not
// choose. `nodeVersion` is one of the type's install parameters, so the
// maintenance panel's install form owns changing it, and a switch of dsh from
// the versions section keeps whatever that form recorded.
import { computed } from "vue";
import { DescriptionList, InfoBar, ScrollRegion, StatusBadge } from "@hanafubuki/extension-sdk/ui";

import { useVersionPage } from "../composables/useVersionPage";

const page = useVersionPage();

const status = computed(() => page.status.value);

/** The Node.js component of the update check, when the instance downloads its own. */
const component = computed(
  () => page.check.value?.components?.find((part) => part.name === "node") ?? null,
);

const facts = computed(() => {
  const found = status.value;
  return [
    {
      label: page.t("node"),
      value: found
        ? found.nodeSource === "own"
          ? page.t("nodeOwn", { version: found.node ?? page.t("unknown") })
          : (found.node ?? page.t("unknown"))
        : page.t("loading"),
    },
    {
      label: page.t("requestedNode"),
      value: found?.nodeVersion ?? page.t("nodeFromInstall"),
    },
    {
      label: page.t("paths"),
      value: found?.nodeSource === "prefix" ? (found.prefix ?? "—") : (found?.nodePath ?? "—"),
    },
  ];
});

/** How this instance gets its Node.js, as one sentence. */
const source = computed(() => {
  const found = status.value;
  if (!found) return "";
  if (found.nodeSource === "prefix") return page.t("nodePrefix", { prefix: found.prefix ?? "" });
  if (found.nodeSource === "own") return page.t("nodeExternal", { path: found.nodePath });
  return page.t("nodeManaged", { version: found.nodeVersion ?? "—" });
});

/** The component's current and next version, as one line. */
const movement = computed(() => {
  const part = component.value;
  if (!part) return "—";
  return [part.current, part.latest !== part.current ? part.latest : null].filter(Boolean).join(" → ");
});
</script>

<template>
  <section class="section">
    <!-- The one region this section scrolls: what it reports, at the height left over. -->
    <ScrollRegion>
      <div class="stack">
        <DescriptionList :rows="facts" />

        <div v-if="component" class="verdict">
          <StatusBadge :tone="component.hasUpdate ? 'warning' : 'success'">
            {{ component.hasUpdate ? page.t("updateAvailable") : page.t("upToDate") }}
          </StatusBadge>
          <span class="verdict__detail mono">{{ movement }}</span>
        </div>

        <InfoBar :open="Boolean(source)" severity="info" :message="source" />
        <p class="note">{{ page.t("nodeMaintenance") }}</p>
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

.verdict {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.verdict__detail {
  color: var(--text-secondary);
  font: var(--type-caption);
}

.mono {
  font-family: var(--font-mono);
}

.note {
  margin: 0;
  color: var(--text-secondary);
  font: var(--type-caption);
  overflow-wrap: anywhere;
}
</style>
