<script setup lang="ts">
import { computed } from "vue";
import {
  DetailSummary,
  DescriptionList,
  StatusBadge,
  InfoBar,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
import CatalogList from "../../shared/CatalogList.vue";
const props = defineProps<{ page: Page; status: Status }>();
const entries = computed(() =>
  (props.page.catalog?.rows ?? []).map((item) => ({
    id: item.version,
    isCurrent: item.version === props.status.installed,
    badges: [
      props.page.t(item.preview ? "preview" : "stable"),
      ...(item.engine ? ["Node.js " + item.engine] : []),
      ...(item.date ? [item.date.slice(0, 10)] : []),
    ],
    switchTitle: props.page.t("switchTo", item.version),
    disabledReason: item.disabled || undefined,
  })),
);
const update = computed(() =>
  props.page.catalog?.rows.find(
    (row) => row.version === props.page.catalog?.latest,
  ),
);
</script>
<template>
  <DetailSummary
    title="DeepSeek Harness"
    :description="page.t(status.nodeSource)"
  >
    <template #badges
      ><StatusBadge v-if="status.installed" tone="accent">{{
        status.installed
      }}</StatusBadge>
      <StatusBadge
        v-if="status.installed"
        :tone="status.preview ? 'warning' : 'success'"
        >{{ page.t(status.preview ? "preview" : "stable") }}</StatusBadge
      >
      <StatusBadge :dot="true" :tone="status.running ? 'success' : 'neutral'">{{
        page.t(status.running ? "running" : "ready")
      }}</StatusBadge></template
    >
  </DetailSummary>
  <DescriptionList
    :rows="[
      {
        label: page.t('latest'),
        value:
          page.catalog?.latest ||
          (page.loading ? '…' : page.t('noStableShort')),
      },
      { label: 'Node.js', value: status.node || page.t('unknown') },
    ]"
  />
  <InfoBar
    v-if="status.nodeSource === 'prefix'"
    severity="warning"
    :message="page.t('globalWarning')"
  />
  <InfoBar
    v-if="status.legacySelector"
    severity="warning"
    :message="page.t('legacy')"
  />
  <InfoBar v-if="status.running" severity="info" :message="page.t('stop')" />
  <InfoBar
    v-else-if="page.catalog && !page.catalog.latest"
    severity="info"
    :message="page.t('noStable')"
  />
  <InfoBar
    v-else-if="update?.disabled"
    severity="warning"
    :message="update.disabled"
  />
  <p class="caption" v-if="page.catalog?.rows.some((r) => r.preview)">
    {{ page.t("previewHint") }}
  </p>
  <CatalogList :page="page" :entries="entries" :switchable="!status.running">
    <template #actions>
      <button
        type="button"
        class="btn btn-primary"
        :disabled="
          status.running ||
          page.loading ||
          !!page.error ||
          page.submitted ||
          page.busy ||
          !page.catalog?.hasUpdate ||
          !update ||
          !!update.disabled
        "
        @click="update && page.change(update.version, true)"
      >
        {{ page.t("update") }}
      </button>
    </template>
  </CatalogList>
</template>
