<script setup lang="ts">
import { computed, ref } from "vue";
import type { Lang, Thread } from "../types";
import type { UiStrings } from "../i18n";
import { threadSlug, threadUrl } from "../lib/deeplink";
import {
  absoluteTime, cleanAuthor, dayKey, fullTime, participants, relativeTime,
} from "../lib/time";
import AuthorAvatar from "./AuthorAvatar.vue";
import MessageChain from "./MessageChain.vue";
import HighlightText from "./HighlightText.vue";

const props = defineProps<{
  thread: Thread;
  lang: Lang;
  strings: UiStrings;
  reading: boolean;
  highlights?: Record<string, number[]>;
  flash?: boolean;
  focused?: boolean;
  isNew?: boolean;
}>();
const emit = defineEmits<{ read: [id: string]; "filter-tag": [tag: string] }>();

const ai = computed(() => props.thread.ai || {});
const first = computed(() => props.thread.messages[0] || ({} as Thread["messages"][0]));
const title = computed(() => ai.value.title?.[props.lang] || props.thread.thread);
const showOriginal = computed(() => props.lang !== "en" && title.value !== props.thread.thread);
const tags = computed(() => [...new Set([
  ...(ai.value.tags || []),
  ...props.thread.messages.flatMap((m) => m.tags || []),
])]);
const statusLabel = computed(() => ({
  open: props.strings.statusOpen,
  answered: props.strings.statusAnswered,
  action_required: props.strings.statusAction,
  announced: props.strings.statusAnnounced,
  unknown: props.strings.statusUnknown,
}[ai.value.status || ""] || ai.value.status));
const summary = computed(() => {
  const text = ai.value.summary?.[props.lang];
  if (text) return { text, isAi: true };
  const msgs = props.thread.messages;
  return { text: msgs[msgs.length - 1]?.summary_no_ai || "", isAi: false };
});
const isMt = computed(
  () => summary.value.isAi && (ai.value.summary_mt_languages || []).includes(props.lang),
);
const outcome = computed(() => {
  const o = ai.value.outcome;
  if (!o) return "";
  return typeof o === "string" ? o : o[props.lang] || o.en || "";
});
const slug = computed(() => threadSlug(props.thread));
const last = computed(() => props.thread.messages[props.thread.messages.length - 1] || first.value);
const people = computed(() => participants(props.thread));
const peopleLine = computed(() =>
  people.value.slice(0, 6).join(" → ")
  + (people.value.length > 6 ? ` +${people.value.length - 6}` : ""));
const fill = (tpl: string, n: number) => tpl.replace("{n}", String(n));
// Threads whose latest message arrived today (local time) get a
// marker + accent edge so they stand out from older cards.
const updatedToday = computed(() =>
  !!last.value.date && dayKey(last.value.date) === dayKey(new Date().toISOString()));
const copied = ref(false);
async function copyLink() {
  const url = threadUrl(slug.value);
  try {
    await navigator.clipboard.writeText(url);
  } catch {
    const ta = document.createElement("textarea");
    ta.value = url;
    document.body.appendChild(ta);
    ta.select();
    document.execCommand("copy");
    ta.remove();
  }
  copied.value = true;
  setTimeout(() => (copied.value = false), 1500);
}
</script>

<template>
  <section class="card" :id="`thread-${slug}`" :data-slug="slug" :class="{ flash, focused, 'today-card': updatedToday }">
    <span class="cardbtns">
      <button class="readbtn" @click="copyLink">
        {{ copied ? strings.copied : strings.copyLink }}
      </button>
      <button v-if="!reading" class="readbtn" @click="emit('read', first.id)">
        {{ strings.read }}
      </button>
    </span>
    <div class="cardhead">
      <AuthorAvatar :author="first.author" />
      <span>
        <strong>{{ cleanAuthor(first.author) }}</strong>
        {{ strings.startedBy }} ·
        <time :datetime="first.date" :title="fullTime(first.date, lang)">
          {{ relativeTime(first.date, lang) }} · {{ absoluteTime(first.date, lang) }}
        </time>
        · {{ fill(strings.msgCount, thread.messages.length) }}
        / {{ fill(strings.peopleCount, people.length) }}
      </span>
      <span v-if="thread.messages.length > 1" class="latest">
        {{ strings.latestReply }}
        <AuthorAvatar :author="last.author" small />
        <strong>{{ cleanAuthor(last.author) }}</strong> ·
        <time :datetime="last.date" :title="fullTime(last.date, lang)">
          {{ relativeTime(last.date, lang) }} · {{ absoluteTime(last.date, lang) }}
        </time>
      </span>
    </div>
    <h2>
      <a class="titlelink" :href="`#thread/${slug}`">
        <HighlightText :text="title" :indices="highlights?.title" />
      </a>
    </h2>
    <div v-if="showOriginal" class="meta">{{ thread.thread }}</div>
    <div class="meta metaline">
      <span v-if="updatedToday" class="todaybadge">{{ strings.updatedToday }}</span>
      <span v-if="isNew" class="newbadge">{{ strings.newBadge }}</span>
      <span v-if="ai.category || first.category">{{ ai.category || first.category }}</span>
      <span v-if="ai.status" class="status" :class="`status-${ai.status}`">{{ statusLabel }}</span>
      <button v-for="tag in tags" :key="tag" class="tag tagbtn" @click="emit('filter-tag', tag)">{{ tag }}</button>
    </div>
    <p v-if="!summary.isAi" class="notice">{{ strings.noAi }}</p>
    <p><HighlightText :text="summary.text" :indices="highlights?.summary" /><span v-if="isMt" class="meta"> ({{ strings.mt }})</span></p>
    <p v-if="outcome && outcome !== 'not stated'" class="outcome">
      <strong>{{ strings.outcome }}</strong>{{ outcome }}
    </p>
    <p v-if="people.length > 1" class="meta people">
      {{ strings.participants }}: {{ peopleLine }}
    </p>
    <MessageChain :thread="thread" :lang="lang" :strings="strings" :highlights="highlights" :reading="reading" />
  </section>
</template>

<style scoped>
.card { background: var(--surface); border: 1px solid var(--border);
  border-radius: 10px; padding: 20px 22px; margin: 0 0 18px;
  scroll-margin-top: 130px; transition: box-shadow .4s; }
.card.flash { box-shadow: 0 0 0 2px var(--accent); }
.card.focused { border-color: var(--accent); }
.cardhead { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px;
  color: var(--muted); font-size: .9rem; margin-bottom: 8px; padding-right: 170px; }
.cardhead strong { color: var(--text); }
.cardhead .latest { flex: 1 1 100%; display: flex; flex-wrap: wrap;
  align-items: center; gap: 4px 8px; }
.cardhead .avatar { margin-right: 2px; }
.people { margin: 10px 0 0; }
.card h2 { font-size: 1.25rem; line-height: 1.45; margin: 0 0 6px; }
.titlelink { color: inherit; }
.titlelink:hover { text-decoration: underline; }
.cardbtns { float: right; display: flex; gap: 6px; }
.readbtn { border: 1px solid var(--border); background: transparent;
  color: var(--muted); border-radius: 999px; padding: 2px 12px; cursor: pointer;
  font-size: .85rem; }
.status { font-weight: 700; }
.status-open { color: #2456a6; } .status-answered { color: #2e7d32; }
.status-action_required { color: #b26a00; } .status-announced { color: #6a4fa3; }
html[data-theme="dark"] .status-open { color: #8ab4f8; }
html[data-theme="dark"] .status-answered { color: #81c784; }
html[data-theme="dark"] .status-action_required { color: #e0a458; }
html[data-theme="dark"] .status-announced { color: #b39ddb; }
.newbadge { background: var(--accent); color: var(--bg); border-radius: 4px;
  padding: 0 6px; font-size: .75rem; font-weight: 700; }
.metaline { display: flex; flex-wrap: wrap; align-items: center;
  gap: 8px 14px; line-height: 1.6; margin: 4px 0 10px; }
.todaybadge { border: 1px solid var(--accent); color: var(--accent);
  border-radius: 4px; padding: 0 6px; font-size: .75rem; font-weight: 700; }
.card.today-card { border-left: 3px solid var(--accent); }
.tagbtn { border: none; cursor: pointer; color: inherit; font: inherit; }
.tagbtn:hover { text-decoration: underline; }
.outcome { margin-top: 12px; padding: 10px 14px; background: var(--chip);
  border-radius: 8px; }
body.reading .card { border: none; background: transparent; padding: 0; }
@media print { .card { border: none; border-bottom: 1px solid #ccc; border-radius: 0; }
  .cardbtns { display: none; } }
</style>
