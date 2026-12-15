<script setup lang="ts">
import { computed, ref } from "vue";
import {
  SectionShell,
  VersionEntryList,
  BaseInput,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "./manager";
const props = defineProps<{
  page: Page;
  entries: VersionListEntry[];
  switchable: boolean;
}>();
const query = ref("");
const filtered = computed(() => {
  const value = query.value.trim().toLowerCase();
  return value
    ? props.entries.filter((row) =>
        [row.id, ...(row.badges ?? [])].join(" ").toLowerCase().includes(value),
      )
    : props.entries;
});
</script>
<template>
  <SectionShell
    :title="page.t(page.id === 'node' ? 'runtime' : 'versions')"
    :loading="page.loading"
    :has-content="!!page.catalog"
  >
    <template #actions><slot name="actions" /></template>
    <BaseInput
      class="search"
      type="search"
      :model-value="query"
      :placeholder="page.t('filter')"
      :aria-label="page.t('filter')"
      @update:model-value="(value) => (query = String(value ?? ''))"
    />
    <VersionEntryList
      :entries="filtered"
      :source-key="page.id + '-' + query"
      scrollable
      :switchable="switchable"
      :busy="page.busy || page.submitted || page.loading || !!page.error"
      :empty-text="page.t('noMatches')"
      @activate="(id) => page.change(id)"
    />
  </SectionShell>
</template>
