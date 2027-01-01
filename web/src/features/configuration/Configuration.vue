<script setup lang="ts">
import { computed, ref } from "vue";
import {
  ConfirmDialog,
  InfoBar,
  RefreshButton,
  SectionShell,
  SettingsGroup,
  SettingsRow,
  StatusBadge,
  useDeferredPresence,
} from "../../shared/nativeUi";
import Icon from "../../shared/Icon.vue";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";

const props = defineProps<{ page: Page; status: Status }>();

const global = computed(() => props.status.nodeSource === "prefix");

const confirming = ref(false);
const confirmedInstance = ref<{identity: string; revision: number} | null>(null);
const dialog = useDeferredPresence(
  () => confirming.value,
  () => { confirming.value = false; confirmedInstance.value = null; },
);
const copyHelp = computed(() => {
  const { status, page } = props;
  if (!status.homePath) return page.t("copyIsolation");
  if (status.running) return page.t("copyRunning");
  return page.t(status.canCopyHome ? "copyHelp" : "copyUnavailable");
});
const copyDisabled = computed(
  () => !props.status.canCopyHome || props.page.loading || !!props.page.error,
);

const changedSinceConfirmation = computed(() => !confirmedInstance.value ||
  confirmedInstance.value.identity !== props.status.identity || confirmedInstance.value.revision !== props.status.revision);

function openConfirmation() {
  confirmedInstance.value = {identity: props.status.identity, revision: props.status.revision};
  confirming.value = true;
}
async function copy() {
  if (!confirmedInstance.value || changedSinceConfirmation.value) return;
  const expected = confirmedInstance.value;
  // Close the confirmation immediately so the operation's Cancel action is usable.
  confirming.value = false;
  await props.page.copy(expected);
}

const rows = computed(() => {
  const { page, status } = props;
  return [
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
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy"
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
        <Icon name="settings" />
        {{ page.t("settings") }}
      </button>
    </template>

    <SettingsGroup>
      <SettingsRow title="DSH_HOME" :stacked="page.compact">
        <template #description>
          <span class="configuration-value">{{ status.homePath || page.t("system") }}</span>
        </template>
        <StatusBadge :tone="status.homePath ? 'success' : 'neutral'">
          {{ page.t(status.homePath ? "isolated" : "inherited") }}
        </StatusBadge>
      </SettingsRow>
      <SettingsRow v-for="row in rows" :key="row.label" :title="row.label">
        <template #description>
          <span class="configuration-value">{{ row.value }}</span>
        </template>
      </SettingsRow>
      <SettingsRow
        v-if="!global"
        :title="page.t('copyTitle')"
        :description="copyHelp"
        :stacked="page.compact"
      >
        <button
          type="button"
          class="btn"
          :disabled="page.busy || copyDisabled"
          @click="openConfirmation"
        >
          <Icon name="copy" />
          {{ page.t("copy") }}
        </button>
        <button v-if="page.copying" type="button" class="btn" :disabled="page.cancelling" @click="page.cancelCopy()">
          {{ page.t(page.cancelling ? "copyCancelling" : "copyCancel") }}
        </button>
      </SettingsRow>
    </SettingsGroup>

    <InfoBar
      :open="!!page.actionError"
      severity="error"
      :message="page.actionError"
      @dismiss="page.actionError = ''"
    />
    <InfoBar
      :open="!!page.copyNotice"
      severity="info"
      :message="page.copyNotice"
      @dismiss="page.copyNotice = ''"
    />
    <ConfirmDialog
      v-if="dialog.present"
      :open="dialog.open"
      :title="page.t('copyTitle')"
      :message="page.t('copyWarning')"
      :confirm-label="page.t('copyConfirm')"
      :confirm-disabled="copyDisabled || changedSinceConfirmation"
      :busy="page.busy"
      @confirm="copy"
      @close="dialog.closed"
    />
  </SectionShell>
</template>
