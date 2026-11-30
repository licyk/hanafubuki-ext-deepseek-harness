<script setup lang="ts">
// dsh's dist-tags: the tags a switch may name, each its own row.
import App from "../App.vue";
import DistTagsView from "../views/DistTagsView.vue";
</script>

<template>
  <App read="distTags">
    <DistTagsView />
  </App>
</template>
