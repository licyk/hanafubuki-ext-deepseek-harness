<script setup lang="ts">
import { computed, ref } from "vue";
import * as frame from "@hanafubuki/extension-sdk/frame";
import {
  InfoBar,
  RefreshButton,
  SectionShell,
  VersionEntryList,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
import SectionNotices from "../../shared/SectionNotices.vue";
import Icon from "../../shared/Icon.vue";

const props = defineProps<{ page: Page; status: Status }>();

const managed = computed(() => props.status.nodeSource === "managed");
const unlocked = computed(
  () => managed.value && !props.status.running && !!props.status.installed,
);
const currentPolicy = computed(() => props.status.nodeVersion || "");

/** The policy's readable label for the status grid, by value. */
const policyTexts = [
  { value: "", key: "defaultNode" },
  { value: "lts", key: "autoLts" },
  { value: "latest", key: "autoLatest" },
] as const;

function policyText(value: string) {
  return props.page.t(policyTexts.find((policy) => policy.value === value)?.key ?? "defaultNode");
}

const entries = computed<VersionListEntry[]>(() =>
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

const contentReady = computed(() => !!(props.page.status && props.page.catalog));
</script>
<template>
  <SectionShell
    title="Node.js"
    :help="
      page.t(
        managed
          ? 'nodeManaged'
          : status.nodeSource === 'prefix'
            ? 'nodeGlobal'
            : 'nodeExternal',
      )
    "
    :loading="page.loading"
    :error="page.error"
    :has-content="contentReady"
    @retry="page.refresh(true)"
  >
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy || page.submitted"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
      <button
        v-if="managed"
        type="button"
        class="btn"
        :disabled="!unlocked || page.busy || page.submitted || page.loading || !!page.error"
        @click="frame.openDialog('node-policy')"
      >
        <Icon name="settings-2" :size="16" />
        {{ page.t("policyAction") }}
      </button>
    </template>

    <div class="version-fill">
      <dl class="kv-grid">
        <div>
          <dt>{{ page.t("currentRuntime") }}</dt>
          <dd class="mono">{{ status.node || page.t("missing") }}</dd>
        </div>
        <div>
          <dt>{{ page.t("engine") }}</dt>
          <dd class="mono">{{ status.engine || page.t("unspecified") }}</dd>
        </div>
        <div>
          <dt>{{ page.t("policy") }}</dt>
          <dd v-if="managed">{{ policyText(currentPolicy) }}</dd>
          <dd v-else>{{ page.t(status.nodeSource) }}</dd>
        </div>
      </dl>

      <SectionNotices :page="page" />
      <InfoBar
        :open="!!status.recordedNode && status.recordedNode !== status.node"
        severity="warning"
        :message="page.t('mismatch', status.recordedNode ?? '')"
      />
      <InfoBar
        :open="managed && !unlocked"
        severity="info"
        :message="page.t(status.running ? 'stop' : 'unknownVersion')"
      />

      <section class="version-history-section">
        <h4>{{ page.t("nodeVersions") }}</h4>
        <VersionEntryList
          :entries="entries"
          source-key="node"
          :switchable="unlocked"
          :busy="page.busy || page.submitted || page.loading || !!page.error"
          fill
          :empty-text="page.t('noVersions')"
          @activate="(id) => page.change(id)"
        />
      </section>
    </div>
  </SectionShell>
</template>
