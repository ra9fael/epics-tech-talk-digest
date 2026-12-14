<script setup lang="ts">
import type { Lang, Thread } from "../types";

const props = defineProps<{ thread: Thread; lang: Lang; label: string; highlights?: Record<string, number[]> }>();
import HighlightText from "./HighlightText.vue";

function textOf(id: string, fallback?: string): string {
  return props.thread.ai?.message_summaries?.[id]?.[props.lang] || fallback || "";
}
</script>

<template>
  <p class="meta chain-label">{{ label }}</p>
  <ol class="chain">
    <li v-for="m in thread.messages" :key="m.id">
      <a :href="m.link">{{ m.title }}</a><br />
      <span class="meta">{{ m.author }} · {{ m.date }}</span>
      <template v-if="textOf(m.id, m.summary_no_ai)"><br /><HighlightText :text="textOf(m.id, m.summary_no_ai)" :indices="highlights?.[`chain:${m.id}`]" /></template>
    </li>
  </ol>
</template>

<style scoped>
.chain-label { margin-top: 12px; }
ol.chain { list-style: none; margin: 12px 0 0; padding: 0 0 0 18px; position: relative; }
ol.chain::before { content: ""; position: absolute; left: 5px; top: 8px; bottom: 8px;
  width: 2px; background: var(--border); }
ol.chain li { margin: 0 0 14px; position: relative; }
ol.chain li::before { content: ""; position: absolute; left: -17px; top: 9px;
  width: 8px; height: 8px; border-radius: 50%; background: var(--accent); }
</style>
