<script setup lang="ts">
import { InfoBar } from "@hanafubuki/extension-sdk/ui";
import type { Page } from "./manager";
defineProps<{ page: Page }>();
</script>
<template>
  <InfoBar :open="!!page.error" severity="error" :title="page.t('stale')" :message="page.error">
    <template #action
      ><button type="button" class="btn" @click="page.refresh(true)">
        {{ page.t("retry") }}
      </button></template
    >
  </InfoBar>
  <InfoBar
    :open="!!page.actionError"
    severity="error"
    :message="page.actionError"
    @dismiss="page.actionError = ''"
  />
  <InfoBar :open="page.submitted" severity="success" :message="page.t('started')" />
</template>
