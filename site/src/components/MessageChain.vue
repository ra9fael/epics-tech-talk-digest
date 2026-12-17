<script setup lang="ts">
import { computed, ref } from "vue";
import type { Lang, Message, Thread } from "../types";
import type { UiStrings } from "../i18n";
import {
  absoluteTime, cleanAuthor, fullTime, intervalText, relativeTime,
} from "../lib/time";
import AuthorAvatar from "./AuthorAvatar.vue";
import HighlightText from "./HighlightText.vue";

const props = defineProps<{
  thread: Thread;
  lang: Lang;
  strings: UiStrings;
  highlights?: Record<string, number[]>;
  reading?: boolean;
}>();

// Chain order (Ren, 2026-12-15): newest first in the list, so the
// latest reply sits right under the summary; oldest first in reading
// mode, to follow the discussion as it developed. Long chains fold in
// list view only: more than 6 messages shows the newest 2 and oldest 2,
// expanding reveals all. Reading mode and a search hit inside the
// folded middle always show everything.
const FOLD_THRESHOLD = 6;
const expanded = ref(false);
const messages = computed(() => props.thread.messages);
const hidden = computed(() =>
  messages.value.length > FOLD_THRESHOLD
    ? messages.value.slice(2, -2)
    : [],
);
const hiddenHasHighlight = computed(() =>
  hidden.value.some((m) => props.highlights?.[`chain:${m.id}`]?.length),
);
const folded = computed(() =>
  hidden.value.length > 0 && !expanded.value && !props.reading && !hiddenHasHighlight.value,
);
type Row = { kind: "msg"; m: Message; index: number } | { kind: "fold"; count: number };
const rows = computed<Row[]>(() => {
  const chronological = messages.value
    .map((m, index) => ({ kind: "msg" as const, m, index }));
  const display = props.reading ? chronological : [...chronological].reverse();
  if (!folded.value) return display;
  return [
    ...display.slice(0, 2),
    { kind: "fold" as const, count: hidden.value.length },
    ...display.slice(-2),
  ];
});

function textOf(id: string, fallback?: string): string {
  return props.thread.ai?.message_summaries?.[id]?.[props.lang] || fallback || "";
}
// Per-message original text (English, quotes stripped, already in the
// shipped data): collapsed in list view, open in reading mode. Full
// translated originals were rejected 2026-12-18: pre-translating every
// message x 7 languages blows the AI budget and republishes full mail.
const openOriginals = ref<Record<string, boolean>>({});
function originalOpen(id: string): boolean {
  return openOriginals.value[id] ?? !!props.reading;
}
function toggleOriginal(id: string) {
  openOriginals.value = { ...openOriginals.value, [id]: !originalOpen(id) };
}
// Split original text into paragraphs and linkify bare URLs.
type Segment = { text: string; href?: string };
function paragraphs(text: string): Segment[][] {
  return text.split(/\n\n+/).map((para) =>
    para.split(/(https?:\/\/[^\s)]+)/g).filter(Boolean)
      .map((part) => part.startsWith("http")
        ? { text: part, href: part } : { text: part }));
}
function interval(index: number): string {
  if (index === 0) return "";
  const gap = intervalText(messages.value[index - 1].date, messages.value[index].date);
  return gap ? `${gap} ${props.strings.laterReply}` : "";
}
</script>

<template>
  <p class="meta chain-label">{{ strings.chain }}</p>
  <ol class="chain">
    <template v-for="row in rows" :key="row.kind === 'fold' ? 'fold' : row.m.id">
      <li v-if="row.kind === 'fold'" class="foldrow">
        <button class="foldbtn" @click="expanded = true">
          {{ strings.showAll.replace("{n}", String(messages.length)) }}
          ({{ row.count }})
        </button>
      </li>
      <li v-else>
        <div class="nodehead">
          <AuthorAvatar :author="row.m.author" small />
          <strong>{{ cleanAuthor(row.m.author) }}</strong>
          <time class="meta" :datetime="row.m.date" :title="fullTime(row.m.date, lang)">
            {{ relativeTime(row.m.date, lang) }} · {{ absoluteTime(row.m.date, lang) }}
          </time>
          <span v-if="interval(row.index)" class="gap">{{ interval(row.index) }}</span>
        </div>
        <a :href="row.m.link" target="_blank" rel="noopener">{{ row.m.title }}</a>
        <template v-if="textOf(row.m.id, row.m.summary_no_ai)">
          <br />
          <HighlightText
            :text="textOf(row.m.id, row.m.summary_no_ai)"
            :indices="highlights?.[`chain:${row.m.id}`]"
          />
        </template>
        <template v-if="row.m.new_content">
          <br />
          <button class="origbtn" :aria-expanded="originalOpen(row.m.id)"
            @click="toggleOriginal(row.m.id)">
            <svg class="orig-icon" viewBox="0 0 24 24" aria-hidden="true">
              <path d="M6 2h9l5 5v15H6z" fill="none" stroke="currentColor"
                stroke-width="1.8" stroke-linejoin="round" />
              <path d="M14 2v6h6M9 13h6M9 17h6" fill="none"
                stroke="currentColor" stroke-width="1.8"
                stroke-linecap="round" stroke-linejoin="round" />
            </svg>
            {{ originalOpen(row.m.id) ? strings.hideOriginal : strings.showOriginal }}
            <span aria-hidden="true">{{ originalOpen(row.m.id) ? "▾" : "▸" }}</span>
          </button>
          <div v-if="originalOpen(row.m.id)" class="original">
            <p class="meta orig-note">{{ strings.originalNote }}</p>
            <p v-for="(para, pi) in paragraphs(row.m.new_content)"
              :key="pi" class="orig-text">
              <template v-for="(seg, si) in para" :key="si">
                <a v-if="seg.href" :href="seg.href" target="_blank"
                  rel="noopener">{{ seg.text }}</a>
                <template v-else>{{ seg.text }}</template>
              </template>
            </p>
            <p v-if="row.m.new_content.endsWith('…') || row.m.new_content.length >= 2000"
              class="meta orig-note">{{ strings.originalTruncated }}</p>
          </div>
        </template>
      </li>
    </template>
  </ol>
  <button
    v-if="expanded && hidden.length && !reading"
    class="foldbtn"
    @click="expanded = false"
  >
    {{ strings.collapse }}
  </button>
</template>

<style scoped>
.chain-label { margin-top: 12px; }
ol.chain { list-style: none; margin: 12px 0 0; padding: 0 0 0 18px; position: relative; }
ol.chain::before { content: ""; position: absolute; left: 5px; top: 8px; bottom: 8px;
  width: 2px; background: var(--border); }
ol.chain li { margin: 0 0 14px; position: relative; }
ol.chain li::before { content: ""; position: absolute; left: -17px; top: 9px;
  width: 8px; height: 8px; border-radius: 50%; background: var(--accent); }
.nodehead { display: flex; flex-wrap: wrap; align-items: center; gap: 4px 9px;
  font-size: .92rem; }
.gap { background: var(--chip); border-radius: 999px; padding: 0 8px;
  font-size: .78rem; color: var(--muted); }
.foldbtn { border: 1px dashed var(--border); background: transparent;
  color: var(--muted); border-radius: 999px; padding: 2px 14px; cursor: pointer;
  font-size: .85rem; }
.foldbtn:hover { color: var(--accent); border-color: var(--accent); }
.origbtn { border: none; background: transparent; color: var(--muted);
  cursor: pointer; font-size: .82rem; padding: 2px 0; display: inline-flex;
  align-items: center; gap: 4px; }
.orig-icon { width: 14px; height: 14px; flex: none; }
.origbtn:hover { color: var(--accent); }
.original { margin: 6px 0 2px; padding: 10px 14px; border-left: 3px solid var(--border);
  background: var(--surface); border-radius: 0 8px 8px 0; }
.orig-note { margin: 0 0 6px; font-size: .8rem; }
.orig-text { margin: 0 0 8px; word-break: break-word;
  font-size: .92rem; line-height: 1.65; }
.orig-text:last-child { margin-bottom: 0; }
@media print { .foldbtn, .origbtn { display: none; } }
</style>
