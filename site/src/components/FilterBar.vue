<script setup lang="ts">
import type { UiStrings } from "../i18n";
import { STATUSES } from "../lib/filter";

defineProps<{
  strings: UiStrings;
  tags: string[];
  selStatus: string | null;
  selTag: string | null;
}>();
const emit = defineEmits<{
  "update:selStatus": [status: string | null];
  "update:selTag": [tag: string | null];
}>();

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
    <div v-if="tags.length" class="row">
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
    </div>
  </div>
</template>

<style scoped>
.filterbar { margin: 0 0 14px; }
.row { display: flex; flex-wrap: wrap; gap: 6px; margin-bottom: 6px; }
.row button { padding: 2px 11px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: var(--muted);
  cursor: pointer; font-size: .85rem; }
.row button.on { font-weight: 700; border-color: var(--accent); color: var(--accent); }
body.reading .filterbar { display: none; }
@media print { .filterbar { display: none; } }
</style>
