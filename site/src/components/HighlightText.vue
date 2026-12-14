<script setup lang="ts">
import { computed } from "vue";

const props = defineProps<{ text: string; indices?: number[] }>();

const segments = computed(() => {
  const marked = new Set(props.indices || []);
  const out: Array<{ text: string; mark: boolean }> = [];
  [...props.text].forEach((ch, i) => {
    const mark = marked.has(i);
    const last = out[out.length - 1];
    if (last && last.mark === mark) last.text += ch;
    else out.push({ text: ch, mark });
  });
  return out;
});
</script>

<template>
  <template v-for="(seg, i) in segments" :key="i">
    <mark v-if="seg.mark">{{ seg.text }}</mark>
    <template v-else>{{ seg.text }}</template>
  </template>
</template>

<style scoped>
mark { background: #ffe08a; color: inherit; border-radius: 2px; padding: 0 1px; }
html[data-theme="dark"] mark { background: #8a6d1f; }
</style>
