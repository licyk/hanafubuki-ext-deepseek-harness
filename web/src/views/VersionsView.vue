<script setup lang="ts">
// dsh versions: the facts of what is installed, the verdict of the update
// check, and every published version as its own switchable row. This is the
// application's version management applied to a package npm publishes: its
// `VersionEntryList` draws the rows, in the one region this section scrolls.
import { computed, ref } from "vue";
import {
  BaseSwitch,
  DescriptionList,
  LoadingState,
  ScrollRegion,
  VersionEntryList,
  type VersionListEntry,
} from "@hanafubuki/extension-sdk/ui";

import UpdateBand from "../components/UpdateBand.vue";
import { isPrerelease } from "../lib/format";
import { useVersionPage } from "../composables/useVersionPage";

const page = useVersionPage();
const scrollRoot = ref<InstanceType<typeof ScrollRegion> | null>(null);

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

    <!-- The one region that scrolls: the section's list, at the height left over. -->
    <ScrollRegion ref="scrollRoot" bordered>
      <LoadingState v-if="!page.versions.value" :text="page.t('loading')" />
      <VersionEntryList
        v-else
        :entries="rows"
        :source-key="`${page.status.value?.instanceId ?? ''}:${showPrereleases}`"
        :busy="blocked"
        :empty-text="page.t('noVersions')"
        @activate="page.switchTo($event)"
      />
    </ScrollRegion>
  </section>
</template>

<style scoped>
/*
 * The page's height is its content's (the host sizes the frame to that), so
 * the list's region cannot take "whatever is left": it is bounded instead, and
 * scrolls inside that bound while the page around it stays put.
 */
.section {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  min-height: 0;
}

/*
 * The one bounded, scrolling box. Its height is the window's, less the pinned
 * part above it and the page's own padding, so the list fills the instance's
 * management panel and shrinks with the window; `--frame-window-height` is the
 * browser's usable height, not the frame's (see `useWindowHeight`).
 */
.section :deep(.manage-scroll-region) {
  height: clamp(200px, calc(var(--frame-window-height) - 90px), 900px);
  min-height: 0;
  flex: 0 0 auto;
}

.pinned {
  display: flex;
  /* Its own height, never the region's: only the region below gives way. */
  flex: 0 0 auto;
  flex-direction: column;
  gap: var(--space-3);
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
