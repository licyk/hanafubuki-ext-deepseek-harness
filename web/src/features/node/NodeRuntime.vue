<script setup lang="ts">
import { computed, ref } from "vue";
import {
  SelectionDialog,
  RefreshButton,
  SectionShell,
  VersionEntryList,
  useDeferredPresence,
  type VersionListEntry,
} from "../../shared/nativeUi";
import type { Page } from "../../shared/manager";
import type { Status } from "../../shared/contracts";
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
  (props.page.catalog?.rows ?? []).map((item) => {
    // Running, an uninstalled dsh, or a non-managed runtime explains itself
    // on every row; the backend's own per-row verdicts come after it.
    const blocked =
      props.status.running
        ? props.page.t("stop")
        : !unlocked.value
          ? props.page.t(!props.status.installed ? "unknownVersion" : props.status.nodeSource)
          : "";
    return {
      id: item.version,
      isCurrent: item.version === props.status.node,
      badges: [
        item.lts ? "LTS · " + item.lts : "",
        item.preview ? props.page.t("preview") : "",
        item.npm ? "npm " + item.npm : "",
        item.date || "",
      ].filter(Boolean),
      switchTitle: props.page.t("switchTo", item.version),
      disabledReason: blocked || item.disabled || undefined,
    };
  }),
);

/*
 * The policy dialog: a draft selection is applied on confirm, so opening it
 * and changing one's mind leaves the instance alone.
 */
const policyOpen = ref(false);
const policyDraft = ref("");
const policyPresence = useDeferredPresence(
  () => policyOpen.value,
  () => (policyOpen.value = false),
);

function openPolicy() {
  policyDraft.value = currentPolicy.value;
  policyOpen.value = true;
}

function applyPolicy(value: string) {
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
        :disabled="page.busy"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
      <button
        v-if="managed"
        type="button"
        class="btn"
        :disabled="!unlocked || page.busy || page.loading || !!page.error"
        @click="openPolicy"
      >
        <Icon name="settings-2" :size="16" />
        {{ page.t("policyAction") }}
      </button>
    </template>

    <div class="version-fill">
      <InfoBar
        :open="!!page.actionError"
        severity="error"
        :message="page.actionError"
        @dismiss="page.actionError = ''"
      />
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

      <section class="version-history-section">
        <h4>{{ page.t("nodeVersions") }}</h4>
        <VersionEntryList
          :entries="entries"
          source-key="node"
          switchable
          :busy="page.busy || page.loading || !!page.error"
          fill
          :empty-text="page.t('noVersions')"
          @activate="(id: string) => page.change(id)"
        />
      </section>
    </div>

    <SelectionDialog
      v-if="policyPresence.present"
      :title="page.t('policyTitle')"
      :message="page.t('policyHelp')"
      :items="policies"
      v-model="policyDraft"
      :apply-label="page.t('apply')"
      :empty-text="page.t('noVersions')"
      :open="policyPresence.open"
      @confirm="applyPolicy"
      @close="policyPresence.closed"
    />
  </SectionShell>
</template>
