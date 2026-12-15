<script setup lang="ts">
import { computed } from "vue";
import {
  DescriptionList,
  DetailSummary,
  InfoBar,
  StatusBadge,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
import CatalogList from "../../shared/CatalogList.vue";
const props = defineProps<{ page: Page; status: Status }>();
const managed = computed(() => props.status.nodeSource === "managed");
const unlocked = computed(
  () => managed.value && !props.status.running && !!props.status.installed,
);
const facts = computed(() => {
  const { page, status: s } = props;
  return [
    { label: "npm", value: s.npm || page.t("unknown") },
    { label: page.t("path"), value: s.nodePath },
    { label: page.t("platform"), value: page.catalog?.platform || "…" },
    { label: page.t("engine"), value: s.engine || page.t("unspecified") },
    ...(managed.value
      ? [
          {
            label: page.t("policy"),
            value: s.nodeVersion || page.t("defaultNode"),
          },
        ]
      : []),
  ];
});
const entries = computed(() =>
  (props.page.catalog?.rows ?? []).map((item) => ({
    id: item.version,
    isCurrent: item.version === props.status.node,
    badges: [
      item.lts ? "LTS · " + item.lts : "",
      item.preview ? props.page.t("preview") : "",
      item.npm ? "npm " + item.npm : "",
      item.date || "",
    ].filter(Boolean),
    switchTitle: props.page.t("switchTo", item.version),
    disabledReason: item.disabled || undefined,
  })),
);
</script>
<template>
  <DetailSummary
    title="Node.js"
    :description="
      page.t(
        managed
          ? 'nodeManaged'
          : status.nodeSource === 'prefix'
            ? 'nodeGlobal'
            : 'nodeExternal',
      )
    "
  >
    <template #badges
      ><StatusBadge tone="accent">{{
        status.node || page.t("missing")
      }}</StatusBadge
      ><StatusBadge>{{ page.t(status.nodeSource) }}</StatusBadge></template
    >
  </DetailSummary>
  <DescriptionList class="fact" :rows="facts" />
  <InfoBar
    v-if="status.recordedNode && status.recordedNode !== status.node"
    severity="warning"
    :message="page.t('mismatch', status.recordedNode)"
  />
  <InfoBar
    v-if="managed && !unlocked"
    severity="info"
    :message="page.t(status.running ? 'stop' : 'unknownVersion')"
  />
  <div v-if="managed" class="actions">
    <button
      type="button"
      class="btn"
      v-for="option in ['', 'lts', 'latest']"
      :key="option"
      :disabled="
        !unlocked ||
        page.submitted ||
        page.busy ||
        page.loading ||
        !!page.error ||
        option === status.nodeVersion
      "
      @click="page.change(option)"
    >
      {{
        page.t(
          option === "latest"
            ? "autoLatest"
            : option === "lts"
              ? "autoLts"
              : "restore",
        )
      }}
    </button>
  </div>
  <p v-if="managed" class="caption">{{ page.t("autoLatestHelp") }}</p>
  <CatalogList :page="page" :entries="entries" :switchable="unlocked" />
</template>
