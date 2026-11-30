<script setup lang="ts">
// dsh's dist-tags, each its own switchable row: a tag is what a request may
// name instead of a version, so it is managed where versions are — the same
// list, in the same one scrolling region — but on a section of its own, so a
// registry's version list is not buried under its tags.
import { computed, ref } from "vue";
import {
  LoadingState,
  ScrollRegion,
  VersionEntryList,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";

import { publishedDate } from "../lib/format";
import { useVersionPage } from "../composables/useVersionPage";

const page = useVersionPage();
const scrollRoot = ref<InstanceType<typeof ScrollRegion> | null>(null);

/**
 * One row per tag, naming the version it resolves to now. A tag whose version
 * is the installed one is the tag that installs nothing, so it carries the
 * installed pill; the switch asks for the tag, which the backend resolves
 * again when it plans the update.
 */
const rows = computed<VersionListEntry[]>(() => {
  const installed = page.status.value?.installed ?? null;
  return (page.distTags.value?.tags ?? []).map((entry) => ({
    id: entry.tag,
    isCurrent: entry.version === installed,
    badges: [entry.version],
    switchTitle: page.t("switchTo", { version: entry.version }),
  }));
});

const blocked = computed(() => page.busy.value || page.status.value?.running === true);
</script>

<template>
  <section class="section">
    <div class="pinned">
      <p class="note">{{ page.t("distTagsHint") }}</p>
      <div class="toolbar">
        <span class="toolbar__spacer" aria-hidden="true" />
        <span class="note">{{ page.t("registry") }}: {{ page.distTags.value?.registry ?? "—" }}</span>
      </div>
    </div>

    <ScrollRegion ref="scrollRoot" bordered>
      <LoadingState v-if="!page.distTags.value" :text="page.t('loading')" />
      <VersionEntryList
        v-else
        :entries="rows"
        :source-key="`tags:${page.status.value?.instanceId ?? ''}`"
        :busy="blocked"
        :empty-text="page.t('noDistTags')"
        @activate="page.switchTo($event)"
      />
    </ScrollRegion>
  </section>
</template>

<style scoped>
.section {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}

/* One bounded, scrolling box, sized from the window rather than the frame. */
.section :deep(.manage-scroll-region) {
  height: clamp(240px, calc(var(--frame-window-height) - 180px), 900px);
  min-height: 0;
  flex: 0 0 auto;
}

.pinned {
  display: flex;
  flex: 0 0 auto;
  flex-direction: column;
  gap: var(--space-3);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.toolbar__spacer {
  flex: 1 1 auto;
  min-width: 0;
}

.note {
  margin: 0;
  color: var(--text-secondary);
  font: var(--type-caption);
  overflow-wrap: anywhere;
}
</style>
