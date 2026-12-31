<script setup lang="ts">
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { onMounted, onScopeDispose, ref } from "vue";
import { rpc } from "./shared/client";
import { InfoBar } from "./shared/nativeUi";
const props = defineProps<{api:ExtensionApi; instanceId:string}>();
const rows = ref<{label:string;value:string}[]>([]);
const error = ref("");
let alive = true, busy = false, timer: ReturnType<typeof setInterval>;
async function refresh(){
  if (busy) return;
  busy = true;
  try { const value = await rpc<{rows:typeof rows.value}>(props.api, "overview", {instanceId:props.instanceId}); if(alive){rows.value=value.rows;error.value="";} }
  catch {if(alive)error.value=document.documentElement.lang.startsWith("zh") ? "DeepSeek Harness 状态不可用" : "DeepSeek Harness status unavailable";}
  finally {busy=false;}
}
onMounted(()=>{void refresh();timer=setInterval(refresh,3000);});
onScopeDispose(()=>{alive=false;clearInterval(timer);});
</script>
<template><section class="hf-dsh-overview"><InfoBar v-if="error" severity="error" :message="error"/><dl><div v-for="row in rows" :key="row.label"><dt>{{row.label}}</dt><dd class="mono">{{row.value}}</dd></div></dl></section></template>
<style scoped>
.hf-dsh-overview dl {display:grid;gap:var(--space-2,8px)}
.hf-dsh-overview dl>div{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,2fr);gap:var(--space-3,12px)}
.hf-dsh-overview dd{margin:0;overflow-wrap:anywhere;user-select:text}
</style>
