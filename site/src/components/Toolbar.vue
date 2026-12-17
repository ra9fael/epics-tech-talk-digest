<script setup lang="ts">
import { LANGS, type UiStrings } from "../i18n";
import type { Lang } from "../types";

defineProps<{
  lang: Lang;
  months: string[];
  selMonth: string | null;
  query: string;
  themeIcon: string;
  strings: UiStrings;
  days: Array<{ key: string; count: number; day: number }>;
}>();
const emit = defineEmits<{
  "update:lang": [lang: Lang];
  "update:selMonth": [month: string];
  "update:query": [query: string];
  "cycle-theme": [];
  "jump-day": [key: string];
  "expand-all": [];
  "fold-all": [];
}>();
</script>

<template>
  <div class="toolbar">
    <div class="langs">
      <button
        v-for="[code, label] in LANGS"
        :key="code"
        :class="{ on: code === lang }"
        @click="emit('update:lang', code)"
      >
        {{ label }}
      </button>
      <button title="Theme" @click="emit('cycle-theme')">{{ themeIcon }}</button>
    </div>
    <div class="langs">
      <button
        v-for="m in months"
        :key="m"
        :class="{ on: m === selMonth }"
        @click="emit('update:selMonth', m)"
      >
        {{ m }}
      </button>
    </div>
    <div v-if="days.length" class="dayjump">
      <button v-for="d in days" :key="d.key" class="daychip"
        :title="d.key" @click="emit('jump-day', d.key)">
        {{ d.day }}<span class="daycount">({{ d.count }})</span>
      </button>
      <span class="dayjump-sep"></span>
      <button class="daychip" @click="emit('expand-all')">{{ strings.expandAll }}</button>
      <button class="daychip" @click="emit('fold-all')">{{ strings.foldAll }}</button>
    </div>
    <input
      id="search"
      type="search"
      :placeholder="strings.search"
      :value="query"
      @input="emit('update:query', ($event.target as HTMLInputElement).value)"
    />
  </div>
</template>

<style scoped>
.toolbar { position: sticky; top: 0; background: var(--bg); padding: 10px 0 4px; z-index: 5; }
.langs button { margin: 0 6px 8px 0; padding: 3px 12px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: inherit; cursor: pointer;
  font-size: .9rem; }
.langs button.on { font-weight: 700; border-color: var(--accent); color: var(--accent); }
.dayjump { display: flex; gap: 6px; align-items: center; flex-wrap: nowrap;
  overflow-x: auto; padding: 0 0 8px; scrollbar-width: thin; }
.daychip { flex: none; padding: 2px 10px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: var(--muted);
  cursor: pointer; font-size: .85rem; }
.daychip:hover { border-color: var(--accent); color: var(--accent); }
.daycount { font-size: .85em; }
.dayjump-sep { flex: none; width: 1px; height: 16px;
  background: var(--border); margin: 0 2px; }
#search { width: 100%; max-width: 420px; padding: 6px 14px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: inherit; margin: 2px 0 14px; }
body.reading .toolbar { display: none; }
@media print { .toolbar { display: none; } }
</style>
