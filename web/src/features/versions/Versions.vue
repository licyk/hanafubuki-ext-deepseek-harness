<script setup lang="ts">
import { computed, ref } from "vue";
import {
  BaseInput,
  InfoBar,
  RefreshButton,
  SectionShell,
  UpdateHint,
  VersionEntryList,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";
import type { Page } from "../../shared/manager";
import SectionNotices from "../../shared/SectionNotices.vue";
import Icon from "../../shared/Icon.vue";

const props = defineProps<{ page: Page }>();

const status = computed(() => props.page.status);
const catalog = computed(() => props.page.catalog);
const query = ref("");

const entries = computed<VersionListEntry[]>(() =>
  (catalog.value?.rows ?? []).map((item) => ({
    id: item.version,
    isCurrent: item.version === status.value?.installed,
    badges: [
      item.version === catalog.value?.latest ? props.page.t("latestBadge") : "",
      item.preview ? props.page.t("prereleaseBadge") : "",
    ].filter(Boolean),
    switchTitle: props.page.t("switchTo", item.version),
    disabledReason: item.disabled || undefined,
  })),
);

const filteredEntries = computed(() => {
  const value = query.value.trim().toLowerCase();
  return value
    ? entries.value.filter((row) =>
        [row.id, ...(row.badges ?? [])].join(" ").toLowerCase().includes(value),
      )
    : entries.value;
});

const latestRow = computed(() =>
  catalog.value?.rows.find((row) => row.version === catalog.value?.latest),
);
const hasUpdate = computed(() => !!(catalog.value?.hasUpdate && catalog.value.latest));
const contentReady = computed(() => !!(props.page.status && props.page.catalog));
const canUpdate = computed(
  () =>
    hasUpdate.value &&
    !!latestRow.value &&
    !latestRow.value.disabled &&
    !status.value?.running &&
    !props.page.loading &&
    !props.page.busy &&
    !props.page.submitted &&
    !props.page.error,
);
const updateHint = computed(() => props.page.t("updateHint", props.page.t("update")));

function updateLatest() {
  const latest = catalog.value?.latest;
  if (!latest || !canUpdate.value) return;
  void props.page.change(latest, true);
}
</script>
<template>
  <SectionShell
    :title="page.t('versions')"
    :help="page.t('versionHelp')"
    :loading="page.loading"
    :error="page.error"
    :has-content="contentReady"
    @retry="page.refresh(true)"
  >
    <template #hint>
      <UpdateHint
        v-if="hasUpdate"
        :text="updateHint"
        :label="page.t('versionUpdateAvailable')"
      />
    </template>
    <template #actions>
      <RefreshButton
        :busy="page.loading"
        :disabled="page.busy || page.submitted"
        :label="page.t('refresh')"
        @click="page.refresh(true)"
      />
      <button
        type="button"
        class="btn btn-primary"
        :disabled="!canUpdate"
        @click="updateLatest"
      >
        <Icon name="circle-arrow-up" :size="16" />
        {{ page.t("update") }}
      </button>
    </template>

    <div class="version-fill">
      <dl class="kv-grid">
        <div>
          <dt>{{ page.t("currentVersion") }}</dt>
          <dd class="mono">{{ status?.installed ?? "—" }}</dd>
        </div>
        <div>
          <dt>{{ page.t("latestVersion") }}</dt>
          <dd class="mono">{{ catalog?.latest ?? "—" }}</dd>
        </div>
        <div>
          <dt>{{ page.t("availableVersions") }}</dt>
          <dd>{{ catalog ? String(catalog.rows.length) : "—" }}</dd>
        </div>
      </dl>
      <SectionNotices :page="page" />
      <InfoBar :open="!!status?.running" severity="info" :message="page.t('stop')" />
      <InfoBar
        :open="status?.nodeSource === 'prefix'"
        severity="warning"
        :message="page.t('globalWarning')"
      />
      <InfoBar :open="!!status?.legacySelector" severity="warning" :message="page.t('legacy')" />

      <section class="version-history-section">
        <h4>{{ page.t("versions") }}</h4>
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
          :source-key="'versions-' + query"
          :switchable="!status?.running"
          :busy="page.busy || page.submitted || page.loading || !!page.error"
          fill
          :empty-text="query ? page.t('noMatches') : page.t('noVersions')"
          @activate="(id) => page.change(id)"
        />
      </section>
    </div>
  </SectionShell>
</template>
