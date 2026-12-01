<script setup lang="ts">
// dsh versions: the facts of what is installed, the verdict of the update
// check, and every published version as its own switchable row. This is the
// application's version management applied to a package npm publishes: its
// `VersionEntryList` draws the rows, in the one region this section scrolls.
import { computed } from "vue";
import {
  BaseSwitch,
  DescriptionList,
  LoadingState,
  VersionEntryList,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";

import UpdateBand from "../components/UpdateBand.vue";
import { isPrerelease } from "../lib/format";
import { useVersionPage } from "../composables/useVersionPage";

const page = useVersionPage();

const showPrereleases = defineModel<boolean>("showPrereleases", { default: true });

/**
 * The newest stable release, which the list marks as it does in the
 * application: its own `latest` pill. The update check resolves it for the
 * values the instance records, so a check that did not run leaves none marked
 * rather than guessing from the list's order.
 */
const latestVersion = computed(() => page.check.value?.latest ?? null);

/** The versions to show, newest first, pre-releases filtered as asked. */
const available = computed(() =>
  (page.versions.value?.versions ?? []).filter(
    (entry) => showPrereleases.value || !isPrerelease(entry.version),
  ),
);

/** The registry's rows: one per version, the installed one marked in place. */
const rows = computed<VersionListEntry[]>(() => {
  const installed = page.status.value?.installed ?? null;
  return available.value.map((entry) => {
    const badges: string[] = [];
    if (entry.version === latestVersion.value) badges.push(page.t("latest"));
    if (isPrerelease(entry.version)) badges.push(page.t("prerelease"));
    return {
      id: entry.version,
      isCurrent: entry.version === installed,
      badges: badges.length ? badges : undefined,
      switchTitle: page.t("switchTo", { version: entry.version }),
    };
  });
});

const facts = computed(() => [
  {
    label: page.t("currentVersion"),
    value: page.status.value?.installed ?? page.t("notInstalled"),
  },
  {
    label: page.t("latestVersion"),
    value: latestVersion.value ?? "—",
  },
  {
    label: page.t("availableVersions"),
    value: String(page.versions.value?.versions.length ?? 0),
  },
]);

const verdict = computed(() => {
  const found = page.check.value;
  if (!found) return "";
  if (!found.hasUpdate) return page.t("upToDate");
  const from = found.current ?? "—";
  const to = found.latest ?? "—";
  return `${page.t("updateAvailable")}: ${from} → ${to}`;
});

const checkLabel = computed(() => page.strings.value.checkedAt ?? "Checked {time}");

const running = computed(() => page.status.value?.running === true);
const blocked = computed(() => page.busy.value || running.value);
</script>

<template>
  <!--
    One root, so the section is a flex column: the pinned part keeps its
    height and the region under it takes the rest. Two roots would put both
    on the page's column and squeeze the pinned part into the region.
  -->
  <section class="section">
    <!-- What the section pins: the facts, the check's verdict and the toggle. -->
    <div class="pinned">
      <DescriptionList :rows="facts" />

      <UpdateBand
        v-if="page.status.value && page.status.value.nodeSource !== 'prefix'"
        :check="page.check.value"
        :checking="page.checking.value"
        :disabled="page.busy.value"
        :verdict="verdict"
        :check-label="checkLabel"
        :check-action="page.t('checkNow')"
        :checking-label="page.t('checking')"
        :unknown-label="page.t('unknown')"
        :node-label="page.t('node')"
        :update-label="page.t('updateAvailable')"
        checkable
        @check="page.checkNow()"
      />

      <p v-if="running" class="note">{{ page.t("running") }}</p>

      <div class="toolbar">
        <span id="prereleases-label" class="toolbar__label">{{ page.t("showPrereleases") }}</span>
        <BaseSwitch v-model="showPrereleases" aria-labelledby="prereleases-label" />
        <span class="toolbar__spacer" aria-hidden="true" />
        <span class="note">{{ page.t("registry") }}: {{ page.versions.value?.registry ?? "—" }}</span>
      </div>
    </div>

    <!--
      The list is the scrolling region itself (`fill`), as the application's
      version panel does it: no second box around a list that already has its
      own border, and the one region under the pinned part takes what is left.
    -->
    <LoadingState v-if="!page.versions.value" :text="page.t('loading')" />
    <VersionEntryList
      v-else
      :entries="rows"
      :source-key="`${page.status.value?.instanceId ?? ''}:${showPrereleases}`"
      :busy="blocked"
      fill
      :empty-text="page.t('noVersions')"
      @activate="page.switchTo($event)"
    />
  </section>
</template>

<style scoped>
.section {
  display: flex;
  /* The page's height, so the list under the pinned part takes the rest. */
  flex: 1 1 auto;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}

.pinned {
  display: flex;
  /* Its own height, never the region's: only the region below gives way. */
  flex: 0 0 auto;
  flex-direction: column;
  gap: var(--space-3);
}

/*
 * The list is the section's one region. Where the host fills the page it takes
 * what the pinned part leaves (`fill`). Where the page reports its own height —
 * a section — it is bounded in rows rather than in a share of a box the page
 * cannot measure: `vh` here is the frame's own height, which is this page's
 * reported height, so a `vh` ceiling shrinks until it agrees with itself.
 */
.section :deep(.version-list) {
  max-height: calc(var(--frame-list-rows) * 48px);
}

.toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}

.toolbar__label {
  color: var(--text-secondary);
  font: var(--type-caption);
}

.toolbar__spacer {
  flex: 1 1 auto;
  min-width: 0;
}

.toggle {
  display: inline-flex;
  align-items: center;
  gap: var(--space-2);
  color: var(--text-secondary);
  font: var(--type-caption);
}

.note {
  margin: 0;
  color: var(--text-secondary);
  font: var(--type-caption);
  overflow-wrap: anywhere;
}
</style>
