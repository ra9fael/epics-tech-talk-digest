<script setup lang="ts">
import { ref } from "vue";
import type { UiStrings } from "../i18n";
import { STATUSES } from "../lib/filter";
import type { SortMode } from "../lib/time";

defineProps<{
  strings: UiStrings;
  query: string;
  tags: string[];
  selStatus: string | null;
  selTag: string | null;
  selSort: SortMode;
}>();
const emit = defineEmits<{
  "update:query": [query: string];
  "update:selStatus": [status: string | null];
  "update:selTag": [tag: string | null];
  "update:selSort": [mode: SortMode];
}>();

// The tag list only grows over time, so it starts collapsed (Ren,
// 2026-12-15); a selected tag stays visible while collapsed.
const tagsOpen = ref(false);

function statusLabel(s: UiStrings, status: string): string {
  return {
    open: s.statusOpen,
    answered: s.statusAnswered,
    action_required: s.statusAction,
    announced: s.statusAnnounced,
    unknown: s.statusUnknown,
  }[status] || status;
}
</script>

<template>
  <div class="filterbar">
    <input
      id="search"
      type="search"
      :placeholder="strings.search"
      :value="query"
      @input="emit('update:query', ($event.target as HTMLInputElement).value)"
    />
    <div class="row">
      <button :class="{ on: !selStatus }" @click="emit('update:selStatus', null)">
        {{ strings.filterAll }}
      </button>
      <button
        v-for="st in STATUSES"
        :key="st"
        :class="{ on: selStatus === st }"
        @click="emit('update:selStatus', selStatus === st ? null : st)"
      >
        {{ statusLabel(strings, st) }}
      </button>
    </div>
    <div class="row">
      <button :class="{ on: selSort === 'activity' }" @click="emit('update:selSort', 'activity')">
        {{ strings.sortActivity }}
      </button>
      <button :class="{ on: selSort === 'newest' }" @click="emit('update:selSort', 'newest')">
        {{ strings.sortNewest }}
      </button>
      <button :class="{ on: selSort === 'replies' }" @click="emit('update:selSort', 'replies')">
        {{ strings.sortReplies }}
      </button>
    </div>
    <div v-if="tags.length" class="row tagrow" :class="{ open: tagsOpen }">
      <button class="tagtoggle" :aria-expanded="tagsOpen" @click="tagsOpen = !tagsOpen">
        {{ tagsOpen ? "▾" : "▸" }} {{ strings.tagsLabel }} ({{ tags.length }})
      </button>
      <button
        v-if="!tagsOpen && selTag"
        class="on"
        @click="emit('update:selTag', null)"
      >
        {{ selTag }} ×
      </button>
      <template v-if="tagsOpen">
      <button :class="{ on: !selTag }" @click="emit('update:selTag', null)">
        {{ strings.filterAll }}
      </button>
      <button
        v-for="tag in tags"
        :key="tag"
        :class="{ on: selTag === tag }"
        @click="emit('update:selTag', selTag === tag ? null : tag)"
      >
        {{ tag }}
      </button>
      </template>
    </div>
  </div>
</template>

<style scoped>
.filterbar { position: sticky; top: var(--toolbar-h, 0px); z-index: 20;
  background: var(--bg); padding: 2px 0 8px; margin: 0 0 6px; }
/* Expanded tags (75+) scroll internally instead of eating the
   viewport while the filterbar is stuck. */
.tagrow.open { max-height: 168px; overflow-y: auto; align-content: flex-start;
  background: var(--surface); border: 1px dashed var(--border);
  border-radius: 8px; padding: 8px; }
#search { width: 100%; box-sizing: border-box; padding: 7px 16px;
  border: 1px solid var(--border); border-radius: 999px;
  background: var(--surface); color: inherit; margin: 2px 0 10px;
  font-size: .95rem; }
.row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
.row button { padding: 2px 11px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: var(--muted);
  cursor: pointer; font-size: .85rem; }
.row button.on { font-weight: 700; border-color: var(--accent); color: var(--accent); }
body.reading .filterbar { display: none; }
@media print { .filterbar { display: none; } }
</style>
