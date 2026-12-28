<script setup lang="ts">
import { computed, ref } from "vue";
import {
  BaseDialog,
  BaseInput,
  InfoBar,
  RadioMarker,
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
const policyList = ref<HTMLElement | null>(null);
const policyPresence = useDeferredPresence(
  () => policyOpen.value,
  () => (policyOpen.value = false),
);

function openPolicy() {
  policyDraft.value = currentPolicy.value;
  policyOpen.value = true;
}

function applyPolicy() {
  const value = policyDraft.value;
  policyOpen.value = false;
  if (value !== currentPolicy.value) void props.page.change(value);
}

/** Arrow keys move and select, as the shared selectable list does. */
function onPolicyKey(event: KeyboardEvent, index: number) {
  const count = policies.value.length;
  let target = -1;
  if (event.key === "ArrowDown" || event.key === "ArrowRight") target = (index + 1) % count;
  else if (event.key === "ArrowUp" || event.key === "ArrowLeft")
    target = (index - 1 + count) % count;
  else if (event.key === "Home") target = 0;
  else if (event.key === "End") target = count - 1;
  else if (event.key === " " || event.key === "Enter") {
    event.preventDefault();
    policyDraft.value = policies.value[index]!.value;
    return;
  } else return;
  event.preventDefault();
  policyDraft.value = policies.value[target]!.value;
  const rows = policyList.value?.querySelectorAll<HTMLElement>("[role='radio']");
  rows?.[target]?.focus();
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
      <div class="confirm-body">
        <p class="confirm-message">{{ page.t("policyHelp") }}</p>
        <div
          ref="policyList"
          class="policy-list"
          role="radiogroup"
          :aria-label="page.t('policyTitle')"
        >
          <div
            v-for="(policy, index) in policies"
            :key="policy.value || 'default'"
            class="policy-row focus-inset"
            :class="{ 'is-selected': policy.value === policyDraft }"
            role="radio"
            :aria-checked="policy.value === policyDraft"
            :tabindex="policy.value === policyDraft ? 0 : -1"
            @click="policyDraft = policy.value"
            @keydown="onPolicyKey($event, index)"
          >
            <RadioMarker :checked="policy.value === policyDraft" />
            <span class="policy-row__label">{{ policy.label }}</span>
            <span class="policy-row__description">{{ policy.description }}</span>
          </div>
        </div>
      </div>
      <template #footer>
        <button
          type="button"
          class="btn"
          :disabled="policyDraft === currentPolicy"
          @click="applyPolicy"
        >
          {{ page.t("apply") }}
        </button>
        <button type="button" class="btn" @click="policyPresence.closed">
          {{ page.t("cancel") }}
        </button>
      </template>
    </BaseDialog>
  </SectionShell>
</template>

<style scoped>
.confirm-body {
  display: grid;
  gap: var(--space-4);
}
.confirm-message {
  margin: 0;
  overflow-wrap: anywhere;
}
.policy-list {
  display: grid;
  gap: var(--space-0-5);
  min-width: 0;
}
.policy-row {
  display: grid;
  grid-template-columns: auto minmax(0, max-content) minmax(0, 1fr);
  align-items: center;
  gap: var(--space-3);
  min-height: 32px;
  padding: var(--space-1) var(--space-3);
  border-radius: var(--radius-control);
  cursor: pointer;
  transition: background-color var(--motion-state);
}
.policy-row:hover {
  background: var(--fill-subtle-hover);
}
.policy-row:active {
  background: var(--fill-subtle-pressed);
}
.policy-row.is-selected {
  background: var(--fill-subtle-selected);
}
.policy-row__label {
  font: var(--type-body);
}
.policy-row__description {
  color: var(--text-secondary);
  font: var(--type-caption);
  text-align: end;
  overflow-wrap: anywhere;
}
</style>
