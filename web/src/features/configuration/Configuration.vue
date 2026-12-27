<script setup lang="ts">
import { computed } from "vue";
import {
  DescriptionList,
  InfoBar,
  RefreshButton,
  SectionShell,
  StatusBadge,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
import SectionNotices from "../../shared/SectionNotices.vue";

const props = defineProps<{ page: Page; status: Status }>();

const global = computed(() => props.status.nodeSource === "prefix");

const rows = computed(() => {
  const { page, status } = props;
  return [
    { label: "DSH_HOME", value: status.homePath || page.t("system") },
    {
      label: "DSH_AGENTS_HOME",
      value: status.agentsPath || page.t("agentsDefault"),
    },
    { label: "Node.js", value: status.nodePath },
    {
      label: page.t("registry"),
      value: status.registry || page.t("unknown"),
    },
    { label: page.t("sourcePath"), value: status.core },
  ];
});
</script>
<template>
  <SectionShell
    :title="page.t('paths')"
    :help="page.t(global ? 'nodeGlobal' : 'homeHelp')"
    :loading="page.loading"
    :error="page.error"
    :has-content="!!page.status"
    @retry="page.refresh(true)"
  >
    <template #hint>
      <StatusBadge :tone="status.homePath ? 'success' : 'neutral'">{{
        page.t(status.homePath ? "isolated" : "inherited")
      }}</StatusBadge>
    </template>
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy || page.submitted"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
    <button
      v-if="!global"
      type="button"
      class="btn"
      :disabled="page.busy"
      @click="page.settings()"
    >
      {{ page.t("settings") }}
    </button>
    <button
      v-if="!global && status.homePath"
      type="button"
      class="btn"
      :disabled="page.busy || !status.canCopyHome"
      @click="page.copy()"
    >
      {{ page.t("copy") }}
    </button>
    </template>

    <SectionNotices :page="page" />

    <DescriptionList class="fact" :rows="rows" />

  <InfoBar
    :open="!!status.homePath"
    severity="info"
    :message="page.t(status.canCopyHome ? 'copyHelp' : 'copyUnavailable')"
  />
  </SectionShell>
</template>
