<script setup lang="ts">
import { computed, onMounted, ref, watch } from "vue";
import type { Digest, Lang } from "./types";
import { STRINGS } from "./i18n";
import { loadDigest, threadMatches, threadMonth } from "./lib/digest";
import { applyTheme, cycleTheme, type ThemeChoice } from "./lib/theme";
import Toolbar from "./components/Toolbar.vue";
import ThreadCard from "./components/ThreadCard.vue";
import LinkNav from "./components/LinkNav.vue";

// English is the default language.
const lang = ref<Lang>("en");
const digest = ref<Digest | null>(null);
const loaded = ref(false);
const selMonth = ref<string | null>(null);
const query = ref("");
const readingId = ref<string | null>(null);
const themeChoice = ref<ThemeChoice>(null);

const s = computed(() => STRINGS[lang.value]);
const themeIcon = computed(() =>
  themeChoice.value ? (themeChoice.value === "dark" ? "☾" : "☀") : "◐",
);
const months = computed(() =>
  [...new Set((digest.value?.threads || []).map(threadMonth).filter(Boolean))]
    .sort()
    .reverse(),
);
const visible = computed(() =>
  (digest.value?.threads || []).filter((t) =>
    readingId.value
      ? t.messages[0]?.id === readingId.value
      : query.value.trim()
        ? threadMatches(t, query.value, lang.value)
        : threadMonth(t) === selMonth.value,
  ),
);
const subtitle = computed(() => {
  if (!digest.value) return loaded.value ? s.value.noData : s.value.loading;
  const d = digest.value;
  return `${d.date || ""} ${s.value.updated} · ${d.thread_count ?? d.threads.length} ${s.value.topics} · ${s.value.total}${d.message_count ?? ""} ${s.value.messages} · ${s.value.originals}`;
});

watch(lang, () => {
  document.documentElement.lang = lang.value === "zh" ? "zh-CN" : lang.value;
  document.title = s.value.title;
});
watch(months, (m) => {
  if (!selMonth.value || !m.includes(selMonth.value)) selMonth.value = m[0] || null;
});
watch(readingId, (id) => document.body.classList.toggle("reading", !!id));

function onRead(id: string) {
  readingId.value = id;
  window.scrollTo(0, 0);
}
function onCycleTheme() {
  themeChoice.value = cycleTheme();
}

onMounted(async () => {
  themeChoice.value = applyTheme();
  document.title = s.value.title;
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") readingId.value = null;
  });
  digest.value = await loadDigest();
  loaded.value = true;
});
</script>

<template>
  <header class="masthead">
    <h1>{{ s.title }}</h1>
    <p class="sub">{{ subtitle }}</p>
  </header>
  <Toolbar
    v-model:lang="lang"
    v-model:sel-month="selMonth"
    v-model:query="query"
    :months="months"
    :theme-icon="themeIcon"
    :strings="s"
    @cycle-theme="onCycleTheme"
  />
  <main>
    <p v-if="readingId">
      <button class="backbtn" @click="readingId = null">{{ s.back }}</button>
    </p>
    <ThreadCard
      v-for="t in visible"
      :key="t.messages[0]?.id || t.thread"
      :thread="t"
      :lang="lang"
      :strings="s"
      :reading="!!readingId"
      @read="onRead"
    />
    <p v-if="loaded && digest && !visible.length">{{ s.empty }}</p>
  </main>
  <LinkNav :strings="s" />
  <footer>
    <div>© 2026 IMP-CAS Beam Feedback and Machine Protection Group · Ren Fei</div>
    <div>{{ s.disclaimer }}</div>
  </footer>
</template>

<style scoped>
.masthead { border-bottom: 3px double var(--accent); padding-bottom: 14px; margin-bottom: 18px; }
h1 { font-size: 1.7rem; margin: 0 0 4px; letter-spacing: .02em; }
.sub { color: var(--muted); margin: 0; font-size: .92rem; }
.backbtn { border: 1px solid var(--border); background: transparent; color: var(--muted);
  border-radius: 999px; padding: 2px 12px; cursor: pointer; font-size: .85rem; }
footer { margin-top: 36px; border-top: 3px double var(--accent); padding-top: 16px;
  color: var(--muted); font-size: .88rem; }
body.reading footer { display: none; }
</style>
