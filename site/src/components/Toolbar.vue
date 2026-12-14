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
}>();
const emit = defineEmits<{
  "update:lang": [lang: Lang];
  "update:selMonth": [month: string];
  "update:query": [query: string];
  "cycle-theme": [];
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
#search { width: 100%; max-width: 420px; padding: 6px 14px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: inherit; margin: 2px 0 14px; }
body.reading .toolbar { display: none; }
@media print { .toolbar { display: none; } }
</style>
