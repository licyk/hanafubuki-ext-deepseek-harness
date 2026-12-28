<script setup lang="ts">
import { computed, onMounted, ref } from "vue";
import * as frame from "@hanafubuki/extension-sdk/frame";
import { InfoBar, LoadingState, RadioMarker } from "@hanafubuki/extension-sdk/ui";
import type { Status } from "../../shared/contracts";
import { translate, message, type Key } from "../../shared/text";

frame.onLocale((next) => {
  locale.value = next;
});

/** The three channels a managed runtime can follow, in the order they list. */
const policies = computed(() => {
  const t = (key: Key) => translate(locale.value, key);
  return [
    { value: "", label: t("defaultNode"), description: t("defaultNodeHelp") },
    { value: "lts", label: t("autoLts"), description: t("autoLtsHelp") },
    { value: "latest", label: t("autoLatest"), description: t("autoLatestHelp") },
  ];
});

const locale = ref(frame.locale() || "en");
const status = ref<Status | null>(null);
const error = ref("");
const draft = ref("");
const busy = ref(false);
const actionError = ref("");

onMounted(async () => {
  try {
    status.value = await frame.call<Status>("status");
    draft.value = status.value.nodeVersion || "";
  } catch (cause) {
    error.value = message(cause);
  }
});

const loaded = computed(() => !!status.value);
const changed = computed(() => !!status.value && draft.value !== (status.value.nodeVersion || ""));
const locked = computed(() => busy.value || !!error.value || !loaded.value);

/** Arrow keys move and select, as the shared selectable list does. */
function onKey(event: KeyboardEvent, index: number) {
  const count = policies.value.length;
  let target = -1;
  if (event.key === "ArrowDown" || event.key === "ArrowRight") target = (index + 1) % count;
  else if (event.key === "ArrowUp" || event.key === "ArrowLeft")
    target = (index - 1 + count) % count;
  else if (event.key === "Home") target = 0;
  else if (event.key === "End") target = count - 1;
  else if (event.key === " " || event.key === "Enter") {
    event.preventDefault();
    draft.value = policies.value[index]!.value;
    return;
  } else return;
  event.preventDefault();
  draft.value = policies.value[target]!.value;
  const rows = document.querySelectorAll<HTMLElement>("[role='radio']");
  rows[target]?.focus();
}

async function apply() {
  const current = status.value;
  if (!current || busy.value || !changed.value) return;
  busy.value = true;
  actionError.value = "";
  const values = { version: current.installed, nodeVersion: draft.value };
  try {
    await frame.updateInstance(values, "reinstall");
    frame.closeDialog(draft.value);
  } catch (cause) {
    actionError.value = message(cause);
    busy.value = false;
  }
}
</script>
<template>
  <div class="policy-page">
    <LoadingState v-if="!loaded && !error" :text="translate(locale, 'loading')" />
    <InfoBar v-if="error" severity="error" :message="error" />
    <template v-if="loaded">
      <p class="policy-help">{{ translate(locale, "policyHelp") }}</p>
      <InfoBar :open="!!actionError" severity="error" :message="actionError" />
      <div class="policy-list" role="radiogroup" :aria-label="translate(locale, 'policyTitle')">
        <div
          v-for="(policy, index) in policies"
          :key="policy.value || 'default'"
          class="policy-row focus-inset"
          :class="{ 'is-selected': policy.value === draft }"
          role="radio"
          :aria-checked="policy.value === draft"
          :aria-disabled="locked || undefined"
          :tabindex="policy.value === draft ? 0 : -1"
          @click="!locked && (draft = policy.value)"
          @keydown="onKey($event, index)"
        >
          <RadioMarker :checked="policy.value === draft" />
          <span class="policy-row__label">{{ policy.label }}</span>
          <span class="policy-row__description">{{ policy.description }}</span>
        </div>
      </div>
      <div class="policy-footer">
        <button
          type="button"
          class="btn btn-primary"
          :disabled="busy || !changed"
          @click="apply"
        >
          {{ translate(locale, "apply") }}
        </button>
      </div>
    </template>
  </div>
</template>

<style scoped>
.policy-page {
  display: grid;
  gap: var(--space-4);
}
.policy-help {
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
.policy-footer {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}
</style>
