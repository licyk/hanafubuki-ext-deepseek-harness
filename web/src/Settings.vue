<script setup lang="ts">
import type { ExtensionApi } from "@hanafubuki/extension-sdk";
import { computed, onMounted, onScopeDispose, reactive, ref } from "vue";
import { InfoBar, PanelHeader, SettingsGroup, SettingsRow, SettingsSwitch, BaseInput } from "./shared/nativeUi";
import { rpc } from "./shared/client";
import en from "../../locales/en.json";
import zh from "../../locales/zh.json";
const props=defineProps<{api:ExtensionApi}>();
const language=ref(document.documentElement.lang||"en");const observer=new MutationObserver(()=>language.value=document.documentElement.lang||"en");
const chinese=computed(()=>language.value.startsWith("zh"));const text=computed(()=>(chinese.value?zh:en).settings);
const help=computed(()=>chinese.value?"默认每个托管实例使用独立 dsh-home；关闭后继承 DSH_HOME，DSH_AGENTS_HOME 仍独立。配置 npm 和 Node.js 镜像并选择是否跟踪预览版。重启服务和终端后生效，不移动文件。":"Each managed instance has an isolated dsh-home by default. When disabled it inherits DSH_HOME; DSH_AGENTS_HOME remains isolated. Select npm and Node.js mirrors and preview tracking. Restart services and terminals after changing isolation; no files are moved.");
const busy=ref(true),failure=ref(false);const settings=reactive({useInstanceHome:true,trackPreviews:true,npmRegistry:"",nodeMirror:""});let alive=true;
function apply(v:Record<string,unknown>){settings.useInstanceHome=v.useInstanceHome!==false;settings.trackPreviews=v.trackPreviews!==false;settings.npmRegistry=typeof v.npmRegistry==="string"?v.npmRegistry:"";settings.nodeMirror=typeof v.nodeMirror==="string"?v.nodeMirror:"";}
async function load(){busy.value=true;failure.value=false;try{const v=await props.api.settings.get();if(alive)apply(v);}catch{if(alive)failure.value=true;}finally{if(alive)busy.value=false;}}
async function save(key:keyof typeof settings,value:boolean|string){if(busy.value)return;busy.value=true;failure.value=false;try{if(typeof value==="string"&&value.trim()){const u=new URL(value);if(!["http:","https:"].includes(u.protocol)||u.username||u.password||u.search||u.hash)throw Error("Invalid mirror");}const v=await props.api.settings.patch({[key]:value});if(alive)apply(v);if(key==="useInstanceHome")await rpc(props.api,"settings.apply",{});}catch{if(alive)failure.value=true;}finally{if(alive)busy.value=false;}}
onMounted(()=>{observer.observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});void load();});onScopeDispose(()=>{alive=false;observer.disconnect();});
</script>
<template><div class="hf-dsh-settings"><PanelHeader :title="chinese?'DeepSeek Harness 设置':'DeepSeek Harness settings'" :description="help" description-as-help/><InfoBar v-if="failure" severity="error" :message="chinese?'无法保存或同步设置，请检查后重试。':'Could not save or synchronize settings. Check the values and retry.'"/>
<SettingsGroup :title="chinese?'实例与更新':'Instances and updates'"><SettingsRow v-for="key in ['useInstanceHome','trackPreviews'] as const" :key="key" :title="text[key]" :description="text[`${key}Help`]" :control-id="`dsh-${key}`"><SettingsSwitch :id="`dsh-${key}`" :aria-label="text[key]" :model-value="settings[key]" :disabled="busy" @update:model-value="(v:boolean)=>save(key,v)"/></SettingsRow></SettingsGroup>
<SettingsGroup :title="chinese?'下载镜像':'Download mirrors'"><SettingsRow v-for="key in ['npmRegistry','nodeMirror'] as const" :key="key" :title="text[key]" :description="text[`${key}Help`]" :control-id="`dsh-${key}`"><BaseInput :id="`dsh-${key}`" :aria-label="text[key]" :model-value="settings[key]" :disabled="busy" @update:model-value="(v:string)=>settings[key]=v" @blur="save(key,settings[key])"/><button type="button" class="btn" :disabled="busy" @click="save(key,settings[key])">{{chinese?'保存':'Save'}}</button></SettingsRow></SettingsGroup></div></template>
<style scoped>.hf-dsh-settings {display:grid;gap:var(--space-6,24px);padding:var(--space-4,16px)}</style>
