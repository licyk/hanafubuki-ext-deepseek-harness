<script setup lang="ts">
// One management section of the instance: dsh's versions, the Node.js it
// runs, or its configuration. It is the page's whole frame — the host lists
// the three in the instance's rail and opens one at a time — so this file is
// what each of them wears: the section's one refresh at the header's
// trailing end, and an info bar for what an action reported. Everything else
// comes from the backend through the frame client (`status`, `versions`,
// `checkUpdate`, `copyHome`); no page has a network of its own.
import { computed, onMounted, ref, watch } from "vue";
import * as client from "@hanafubuki/extension-sdk/frame";
import { InfoBar, RefreshButton } from "@hanafubuki/extension-sdk/ui";

import { useVersionPage } from "./composables/useVersionPage";
import { useFrameBox } from "./composables/useFrameBox";

const props = defineProps<{
  /** What this frame lists besides the status; the refresh reads only that. */
  read?: "versions" | "distTags" | "none";
}>();

const page = useVersionPage();
// The box the host gave this page: its width, and who scrolls it (see module).
const box = useFrameBox();
/**
 * The width tier the box is at least as wide as (`compact`, `medium`, `wide`).
 * The client stamps the same value on the root's `data-hf-density`, which the
 * UI kit reads; this keeps it at hand for the sections that lay out by it.
 */
const density = computed(() => box.value?.density ?? "compact");

/** The bar's text and severity, kept while it collapses so it leaves with what it showed. */
const bar = ref<{ text: string; severity: "info" | "error" }>({ text: "", severity: "info" });
const barOpen = computed(() => Boolean(page.message.value));

// A message is text and severity: the bar keeps both, so it collapses with
// what it showed rather than emptying itself first.
watch(
  () => page.message.value,
  (text) => {
    if (text) bar.value = { text, severity: page.failed.value ? "error" : "info" };
  },
);

onMounted(() => {
  client.ready();
  // The copy runs on in the backend; it says here when it is done, and the
  // page reads the instance again so the button it leaves behind is right.
  client.on("home-copied", (payload) => {
    const done = payload as { error?: string | null } | null;
    void page.load(props.read ?? "none").then(() => {
      if (done?.error) page.report(done.error, true);
    });
  });
  void page.load(props.read ?? "none");
});
</script>

<template>
  <main class="page" :data-density="density">
    <header class="page__head">
      <span class="page__spacer" aria-hidden="true" />
      <RefreshButton
        :label="page.t('refresh')"
        :busy="page.refreshing.value"
        :disabled="page.loading.value || page.busy.value"
        @click="page.refresh(props.read ?? 'none')"
      />
    </header>

    <InfoBar
      :open="barOpen"
      :severity="bar.severity"
      :message="bar.text"
      @dismiss="page.message.value = ''"
    />

    <slot />
  </main>
</template>

<style scoped>
/*
 * The page's height follows its content, because the host sizes the frame to
 * what this page reports (see `style.css`). It fills the width it is given and
 * never scrolls itself: the section under the header owns the one scroll
 * region, so the page's own height is the pinned part plus that region.
 */
.page {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-3);
  box-sizing: border-box;
  min-width: 0;
}

.page__head {
  display: flex;
  align-items: center;
  gap: var(--space-3);
  flex-wrap: wrap;
}

/* The refresh sits at the trailing end, the place the application's panel
   header puts a section's actions (spec §7.21). The section's own name is the
   host's — the rail entry and the panel header — so the page does not repeat
   it; the spacer keeps the button where that header would. */
.page__spacer {
  flex: 1 1 auto;
  min-width: 0;
}
</style>
