<script setup lang="ts">
import { computed, ref } from "vue";
import {
  BaseDialog,
  BaseInput,
  BaseSelectableList,
  InfoBar,
  RefreshButton,
  SectionShell,
  VersionEntryList,
  useDeferredPresence,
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

interface Policy {
  value: string;
  label: string;
  description: string;
}

/** The three channels a managed runtime can follow, in the order they list. */
const policies = computed<Policy[]>(() => {
  const t = props.page.t;
  return [
    { value: "", label: t("defaultNode"), description: t("defaultNodeHelp") },
    { value: "lts", label: t("autoLts"), description: t("autoLtsHelp") },
    { value: "latest", label: t("autoLatest"), description: t("autoLatestHelp") },
  ];
});

function policyLabel(value: string) {
  return policies.value.find((policy) => policy.value === value)?.label ?? value;
}

function policyDescription(value: string) {
  return policies.value.find((policy) => policy.value === value)?.description ?? "";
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

const query = ref("");
const filteredEntries = computed(() => {
  const value = query.value.trim().toLowerCase();
  return value
    ? entries.value.filter((row) =>
        [row.id, ...(row.badges ?? [])].join(" ").toLowerCase().includes(value),
      )
    : entries.value;
});

/*
 * The policy dialog: a draft selection is applied on confirm, so opening it
 * and changing one's mind leaves the instance alone.
 */
const policyOpen = ref(false);
const policyDraft = ref("");
const policyPresence = useDeferredPresence(() => policyOpen.value, () => (policyOpen.value = false));

function openPolicy() {
  policyDraft.value = currentPolicy.value;
  policyOpen.value = true;
}

function applyPolicy() {
  const value = policyDraft.value;
  policyOpen.value = false;
  if (value !== currentPolicy.value) void props.page.change(value);
}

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
        @click="openPolicy"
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
          <dd v-if="managed">{{ policyLabel(currentPolicy) }}</dd>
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
        <BaseInput
          class="search"
          type="search"
          :model-value="query"
          :placeholder="page.t('filter')"
          :aria-label="page.t('filter')"
          @update:model-value="(value) => (query = String(value ?? ''))"
        />
        <VersionEntryList
          :entries="filteredEntries"
          :source-key="'node-' + query"
          :switchable="unlocked"
          :busy="page.busy || page.submitted || page.loading || !!page.error"
          fill
          :empty-text="query ? page.t('noMatches') : page.t('noVersions')"
          @activate="(id) => page.change(id)"
        />
      </section>
    </div>

    <BaseDialog
      v-if="policyPresence.present"
      :title="page.t('policyTitle')"
      size="compact"
      :open="policyPresence.open"
      @close="policyPresence.closed"
    >
      <div class="policy-body">
        <p class="text-secondary">{{ page.t("policyHelp") }}</p>
        <BaseSelectableList
          v-model="policyDraft"
          :items="policies"
          :label="page.t('policyTitle')"
          :empty-text="page.t('noVersions')"
        >
          <template #item="{ item }">
            <div class="policy-row">
              <strong class="policy-row__label">{{ policyLabel(item.value) }}</strong>
              <span class="policy-row__description">{{ policyDescription(item.value) }}</span>
            </div>
          </template>
        </BaseSelectableList>
      </div>
      <template #footer>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="policyDraft === currentPolicy"
          @click="applyPolicy"
        >
          {{ page.t("apply") }}
        </button>
        <button type="button" class="btn" @click="policyPresence.closed()">
          {{ page.t("cancel") }}
        </button>
      </template>
    </BaseDialog>
  </SectionShell>
</template>

<style scoped>
.policy-body {
  display: grid;
  gap: var(--space-3);
}
.policy-body p {
  margin: 0;
}
.policy-row {
  display: grid;
  gap: var(--space-0-5);
  min-width: 0;
}
.policy-row__label {
  font: var(--type-body-strong);
}
.policy-row__description {
  color: var(--text-secondary);
  font: var(--type-caption);
  overflow-wrap: anywhere;
}
</style>
