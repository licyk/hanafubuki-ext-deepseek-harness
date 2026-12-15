<script setup lang="ts">
import {
  DescriptionList,
  DetailSummary,
  InfoBar,
  StatusBadge,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
defineProps<{ page: Page; status: Status }>();
</script>
<template>
  <DetailSummary
    :title="page.t('paths')"
    :description="
      page.t(status.nodeSource === 'prefix' ? 'nodeGlobal' : 'homeHelp')
    "
  >
    <template #badges
      ><StatusBadge :tone="status.homePath ? 'success' : 'neutral'">{{
        page.t(status.homePath ? "isolated" : "inherited")
      }}</StatusBadge></template
    >
  </DetailSummary>
  <DescriptionList
    class="fact"
    :rows="[
      { label: 'DSH_HOME', value: status.homePath || page.t('system') },
      {
        label: 'DSH_AGENTS_HOME',
        value: status.agentsPath || page.t('agentsDefault'),
      },
      { label: 'Node.js', value: status.nodePath },
      {
        label: page.t('registry'),
        value: status.registry || page.t('unknown'),
      },
      { label: page.t('sourcePath'), value: status.core },
    ]"
  />
  <div v-if="status.nodeSource !== 'prefix'" class="actions">
    <button
      type="button"
      class="btn btn-primary"
      :disabled="page.busy"
      @click="page.settings()"
    >
      {{ page.t("settings") }}
    </button>
    <button
      v-if="status.homePath"
      type="button"
      class="btn"
      :disabled="page.busy || !status.canCopyHome"
      @click="page.copy()"
    >
      {{ page.t("copy") }}
    </button>
  </div>
  <InfoBar
    v-if="status.homePath"
    severity="info"
    :message="page.t(status.canCopyHome ? 'copyHelp' : 'copyUnavailable')"
  />
</template>
