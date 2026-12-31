import { defineExtension, type Disposable } from "@hanafubuki/extension-sdk";
import { defineComponent, h } from "vue";
import App from "./app/App.vue";
import type { PageId } from "./app/pages";
import Overview from "./Overview.vue";
import Settings from "./Settings.vue";
import { TYPES } from "./shared/client";
import { hostComponent } from "./shared/nativeUi";
import "./app/style.css";
export default defineExtension({ activate(api) {
  const page=(pageId:PageId)=>defineComponent({inheritAttrs:false,props:{instanceId:String},setup:props=>()=>props.instanceId?h(App,{api,instanceId:props.instanceId,pageId,key:props.instanceId+pageId}):null});
  const InstanceOverview=defineComponent({inheritAttrs:false,props:{instanceId:String},setup:props=>()=>props.instanceId?h(Overview,{api,instanceId:props.instanceId,key:props.instanceId}):null});
  const Preferences=defineComponent({inheritAttrs:false,setup:()=>()=>h(Settings,{api})});
  let slots:Disposable[]=[],lang="";
  function register(){const next=document.documentElement.lang.startsWith("zh")?"zh":"en";if(lang===next)return;lang=next;slots.forEach(s=>s.dispose());slots=[
    api.contribute.slot({id:"overview",slot:"management:overview",types:TYPES,component:InstanceOverview}),
    api.contribute.slot({id:"versions",slot:"management:sections",types:TYPES,title:lang==="zh"?"版本":"Versions",group:"basics",order:30,icon:hostComponent("lucide","History"),component:page("versions")}),
    api.contribute.slot({id:"node",slot:"management:sections",types:TYPES,title:"Node.js",group:"runtime",order:30,icon:hostComponent("lucide","Box"),component:page("node")}),
    api.contribute.slot({id:"configuration",slot:"management:sections",types:TYPES,title:lang==="zh"?"配置":"Configuration",group:"runtime",order:40,icon:hostComponent("lucide","Settings2"),component:page("configuration")}),
    api.contribute.slot({id:"settings",slot:"settings:sections",title:"DeepSeek Harness",order:10,icon:hostComponent("lucide","Settings2"),component:Preferences}),
  ];}
  register();const observer=new MutationObserver(register);observer.observe(document.documentElement,{attributes:true,attributeFilter:["lang"]});api.onDispose(()=>{observer.disconnect();slots.forEach(s=>s.dispose());});
}});
