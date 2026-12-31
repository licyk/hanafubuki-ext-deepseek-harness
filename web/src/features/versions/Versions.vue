<script setup lang="ts">
import { computed } from "vue";
import {
  InfoBar,
  RefreshButton,
  SectionShell,
  UpdateHint,
  VersionEntryList,
  type VersionListEntry,
} from "../../shared/nativeUi";
import type { Page } from "../../shared/manager";
import Icon from "../../shared/Icon.vue";

const props = defineProps<{ page: Page }>();

const status = computed(() => props.page.status);
const catalog = computed(() => props.page.catalog);

const entries = computed<VersionListEntry[]>(() =>
  (catalog.value?.rows ?? []).map((item) => {
    // The row explains itself: running blocks every switch, and the other
    // reasons come from the backend's own per-row verdicts.
    const blocked =
      status.value?.running
        ? props.page.t("stop")
        : status.value?.nodeSource === "prefix"
          ? props.page.t("globalWarning")
          : status.value?.legacySelector
            ? props.page.t("legacy")
            : "";
    return {
      id: item.version,
      isCurrent: item.version === status.value?.installed,
      badges: [
        item.version === catalog.value?.latest ? props.page.t("latestBadge") : "",
        item.preview ? props.page.t("prereleaseBadge") : "",
      ].filter(Boolean),
      switchTitle: props.page.t("switchTo", item.version),
      disabledReason: blocked || item.disabled || undefined,
    };
  }),
);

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
        :disabled="page.busy"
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
      <InfoBar
        :open="!!page.actionError"
        severity="error"
        :message="page.actionError"
        @dismiss="page.actionError = ''"
      />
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
      <section class="version-history-section">
        <h4>{{ page.t("versions") }}</h4>
        <VersionEntryList
          :entries="entries"
          source-key="versions"
          switchable
          :busy="page.busy || page.loading || !!page.error"
          fill
          :empty-text="page.t('noVersions')"
          @activate="(id: string) => page.change(id)"
        />
      </section>
    </div>
  </SectionShell>
</template>
