<script setup lang="ts">
import { defineComponent, h } from "vue";
import { ExtensionIcon } from "@hanafubuki/extension-sdk/ui";

const icon = defineProps<{ name: string; size?: 12 | 16 | 20 | 24 }>();

// Reserve the icon space while the host loads its Lucide catalogue.
const fallback = defineComponent({
  props: { size: { type: Number, default: 16 } },
  setup(props) {
    return () =>
      h(
        "svg",
        {
          width: props.size,
          height: props.size,
          viewBox: "0 0 24 24",
          fill: "none",
          stroke: "currentColor",
          "stroke-width": 2,
          "stroke-linecap": "round",
          "stroke-linejoin": "round",
          "aria-hidden": "true",
        },
        icon.name === "circle-arrow-up"
          ? [
              h("circle", { cx: 12, cy: 12, r: 10 }),
              h("path", { d: "m16 12-4-4-4 4" }),
              h("path", { d: "M12 16V8" }),
            ]
          : [],
      );
  },
});
</script>
<template>
  <ExtensionIcon :size="size ?? 16" :icon="{ lucide: name }" :fallback="fallback" />
</template>
