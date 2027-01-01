<script setup lang="ts">
import { computed, nextTick, onMounted, ref, watch } from "vue";
import type { Lang, Thread } from "./types";
import { LANGS, STRINGS } from "./i18n";
import { loadIndex, loadLegacyDigest, loadMonth, threadMonth, type DigestIndex } from "./lib/digest";
import { searchThreads } from "./lib/search";
import { parseThreadHash, threadMatchesSlug, threadSlug } from "./lib/deeplink";
import { shortcutAction } from "./lib/shortcuts";
import { collectTags, filterActive, matchesFilter } from "./lib/filter";
import { countNew, isNewThread, LAST_VISIT_KEY, parseLastVisit } from "./lib/lastvisit";
import { dayKey, dayLabel, sortHits, usesDayGroups, type SortMode } from "./lib/time";
import { applyTheme, cycleTheme, type ThemeChoice } from "./lib/theme";
import Toolbar from "./components/Toolbar.vue";
import ThreadCard from "./components/ThreadCard.vue";
import LinkNav from "./components/LinkNav.vue";
import VisitorCount from "./components/VisitorCount.vue";
import FilterBar from "./components/FilterBar.vue";

// English is the default language.
const lang = ref<Lang>("en");
const index = ref<DigestIndex | null>(null);
const monthCache = ref<Record<string, Thread[]>>({});
const loaded = ref(false);
const selMonth = ref<string | null>(null);
const query = ref("");
const readingId = ref<string | null>(null);
const themeChoice = ref<ThemeChoice>("light");
// Page width mode (narrow/medium/wide), remembered per browser.
type WidthMode = "narrow" | "medium" | "wide";
const widthMode = ref<WidthMode>("medium");
function applyWidth(mode: WidthMode) {
  widthMode.value = mode;
  document.body.dataset.width = mode;
  localStorage.setItem("epics-width", mode);
}
const flashSlug = ref<string | null>(null);
const focusedSlug = ref<string | null>(null);
const selStatus = ref<string | null>(null);
const selTag = ref<string | null>(null);
const lastVisit = ref<number | null>(null);
const selSort = ref<SortMode>("activity");

const s = computed(() => STRINGS[lang.value]);
const themeIcon = computed(() => (themeChoice.value === "dark" ? "☾" : "☀"));
const months = computed(() => index.value?.months || []);
const allThreads = computed(() =>
  months.value.flatMap((m) => monthCache.value[m] || []),
);
const threadFilter = computed(() => ({ status: selStatus.value, tag: selTag.value }));
const allTags = computed(() => collectTags(allThreads.value));
const visible = computed(() => {
  if (readingId.value)
    return allThreads.value
      .filter((t) => t.messages[0]?.id === readingId.value)
      .map((thread) => ({ thread, highlights: {} as Record<string, number[]> }));
  const base = query.value.trim()
    ? searchThreads(allThreads.value, query.value, lang.value)
    : filterActive(threadFilter.value)
      ? allThreads.value.map((thread) => ({ thread, highlights: {} as Record<string, number[]> }))
      : (selMonth.value ? monthCache.value[selMonth.value] || [] : [])
          .map((thread) => ({ thread, highlights: {} as Record<string, number[]> }));
  const filtered = filterActive(threadFilter.value)
    ? base.filter((h) => matchesFilter(h.thread, threadFilter.value))
    : base;
  // Search keeps relevance ranking; browsing sorts by the chosen mode,
  // defaulting to latest reply first.
  return query.value.trim() ? filtered : sortHits(filtered, selSort.value);
});
// Date dividers while browsing by latest activity (not searching,
// reading, filtering, or sorting by newest topic / reply count, where
// days would interleave), keyed by each thread's latest message day.
// Day groups older than 7 days start collapsed (Ren, 2026-12-15) so the
// list does not grow unbounded; clicking a divider toggles its group,
// m/o fold or unfold all groups, and a deep-linked thread forces its
// day open. Keyboard navigation never changes fold state.
const dayToggles = ref<Record<string, boolean>>({});
function dayOpen(key: string): boolean {
  if (key in dayToggles.value) return dayToggles.value[key];
  const ageDays = (Date.now() - Date.parse(`${key}T12:00:00`)) / 86400000;
  return ageDays <= 7;
}
function toggleDay(key: string) {
  dayToggles.value = { ...dayToggles.value, [key]: !dayOpen(key) };
}
type Row = {
  divider?: string; dayKey?: string; count?: number; collapsed?: boolean;
  titles?: string[];
  hit?: (typeof visible.value)[number];
};
const browsingDays = computed(() =>
  !readingId.value && !query.value.trim()
  && !filterActive(threadFilter.value) && usesDayGroups(selSort.value));
// Days present in the current list, newest first, for quick jumping.
const dayList = computed(() => {
  if (!browsingDays.value) return [];
  const seen = new Map<string, number>();
  for (const hit of visible.value) {
    const msgs = hit.thread.messages;
    const key = dayKey(msgs[msgs.length - 1]?.date || "");
    if (key) seen.set(key, (seen.get(key) || 0) + 1);
  }
  return [...seen.entries()].map(([key, count]) => ({
    key, count, day: Number(key.slice(8, 10)),
  }));
});
async function jumpToDay(key: string) {
  dayToggles.value = { ...dayToggles.value, [key]: true };
  await nextTick();
  scrollBelowToolbar(document.getElementById(`day-${key}`));
}
const rows = computed<Row[]>(() => {
  if (!browsingDays.value) return visible.value.map((hit) => ({ hit }));
  const dayOf = (hit: (typeof visible.value)[number]) => {
    const msgs = hit.thread.messages;
    return dayKey(msgs[msgs.length - 1]?.date || "");
  };
  const counts = new Map<string, number>();
  const titles = new Map<string, string[]>();
  const forcedOpen = new Set<string>();
  for (const hit of visible.value) {
    const key = dayOf(hit);
    counts.set(key, (counts.get(key) || 0) + 1);
    const list = titles.get(key) || [];
    list.push(hit.thread.ai?.title?.[lang.value] || hit.thread.thread);
    titles.set(key, list);
    // Only a deep link forces its day open; keyboard focus opens the
    // group persistently in moveFocus, so manual collapsing still works
    // while a thread inside is focused.
    if (flashSlug.value && threadMatchesSlug(hit.thread, flashSlug.value))
      forcedOpen.add(key);
  }
  const out: Row[] = [];
  let prevDay = "";
  let collapsed = false;
  for (const hit of visible.value) {
    const msgs = hit.thread.messages;
    const date = msgs[msgs.length - 1]?.date || "";
    const key = dayOf(hit);
    if (key && key !== prevDay) {
      // The newest day starts open even after a long gap, unless the
      // user folded it explicitly.
      const latestDefault = prevDay === "" && !(key in dayToggles.value);
      collapsed = !forcedOpen.has(key) && !latestDefault && !dayOpen(key);
      out.push({
        divider: dayLabel(date, lang.value, s.value.today, s.value.yesterday),
        dayKey: key, count: counts.get(key), collapsed,
        titles: titles.get(key),
      });
      prevDay = key;
    }
    if (!collapsed) out.push({ hit });
  }
  return out;
});
// Group rows into per-day sections so each date divider can stick
// within its own day and be pushed out by the next day (three-layer
// sticky stack, Ren 2026-12-31). Flat lists (search/filter/other
// sorts) become one section without a divider.
type Section = { divider?: Row; hits: NonNullable<Row["hit"]>[] };
const sections = computed<Section[]>(() => {
  const out: Section[] = [];
  for (const row of rows.value) {
    if (row.divider) out.push({ divider: row, hits: [] });
    else if (row.hit) {
      if (!out.length) out.push({ hits: [] });
      out[out.length - 1].hits.push(row.hit);
    }
  }
  return out;
});
const subtitle = computed(() => {
  if (!index.value) return loaded.value ? s.value.noData : s.value.loading;
  const d = index.value;
  const base = `${d.date || ""} ${s.value.updated} · ${d.thread_count ?? ""} ${s.value.topics} · ${s.value.total}${d.message_count ?? ""} ${s.value.messages} · ${s.value.originals}`;
  const n = countNew(allThreads.value, lastVisit.value);
  return n ? `${base} · ${n} ${s.value.newSince}` : base;
});

watch(lang, () => {
  document.documentElement.lang = lang.value === "zh" ? "zh-CN" : lang.value;
  document.title = s.value.title;
});
watch(months, (m) => {
  if (!selMonth.value || !m.includes(selMonth.value)) selMonth.value = m[0] || null;
});
watch(selMonth, async (m) => {
  if (m && !monthCache.value[m]) monthCache.value[m] = await loadMonth(m);
});
async function loadAllMonths() {
  for (const m of months.value)
    if (!monthCache.value[m]) monthCache.value[m] = await loadMonth(m);
}
watch(query, (q) => {
  // Searching looks across all months: fetch any not yet loaded.
  if (q.trim()) loadAllMonths();
});
watch(threadFilter, (f) => {
  if (filterActive(f)) loadAllMonths();
});
watch(readingId, (id) => document.body.classList.toggle("reading", !!id));

function onRead(id: string) {
  readingId.value = id;
  const t = allThreads.value.find((x) => x.messages[0]?.id === id);
  if (t) history.replaceState(null, "", `#thread/${threadSlug(t)}`);
  window.scrollTo(0, 0);
}
function exitReading() {
  readingId.value = null;
  history.replaceState(null, "", location.pathname + location.search);
}
// Deep link: #thread/msg01124 opens that thread's month, scrolls to the
// card and flashes it. Months load on demand until the thread is found.
// Scroll an element to just below the sticky toolbar. Plain
// scrollIntoView({block:"start"}) tucks it underneath the toolbar,
// leaving a cut-off card (Ren, 2026-12-17).
function scrollBelowToolbar(el: HTMLElement | null, withDayDivider = false) {
  if (!el) return;
  // First card of a day: scroll to its date divider instead, so the
  // date stays visible above the card (Ren, 2026-12-17).
  const prev = el.previousElementSibling as HTMLElement | null;
  if (withDayDivider && prev?.classList.contains("datedivider")) el = prev;
  const bar = document.querySelector(".toolbar");
  const filter = document.querySelector(".filterbar");
  const offset = (bar?.getBoundingClientRect().height || 0)
    + (filter?.getBoundingClientRect().height || 0) + 8;
  const rect = el.getBoundingClientRect();
  const cardTop = withDayDivider
    ? (el.nextElementSibling?.getBoundingClientRect().top ?? rect.bottom)
    : rect.top;
  if (rect.top >= offset && rect.bottom <= window.innerHeight
      && cardTop <= window.innerHeight - 80) return;
  const top = rect.top + window.scrollY - offset;
  window.scrollTo({ top, behavior: "smooth" });
}
async function showThread(slug: string) {
  for (const m of months.value) {
    if (!monthCache.value[m]) monthCache.value[m] = await loadMonth(m);
    if (allThreads.value.some((t) => threadMatchesSlug(t, slug))) break;
  }
  const t = allThreads.value.find((x) => threadMatchesSlug(x, slug));
  if (!t) return;
  query.value = "";
  readingId.value = null;
  selMonth.value = threadMonth(t) || selMonth.value;
  await nextTick();
  scrollBelowToolbar(document.getElementById(`thread-${threadSlug(t)}`), true);
  flashSlug.value = slug;
  setTimeout(() => { if (flashSlug.value === slug) flashSlug.value = null; }, 2600);
}
function onCycleTheme() {
  themeChoice.value = cycleTheme();
}
function setAllDays(open: boolean) {
  const toggles: Record<string, boolean> = {};
  for (const hit of visible.value) {
    const msgs = hit.thread.messages;
    const key = dayKey(msgs[msgs.length - 1]?.date || "");
    if (key) toggles[key] = open;
  }
  dayToggles.value = toggles;
}
let lastG = 0;
async function focusEdge(edge: "first" | "last") {
  const list = rows.value.flatMap((r) => (r.hit ? [r.hit] : []));
  if (!list.length) return;
  const slug = threadSlug((edge === "first" ? list[0] : list[list.length - 1]).thread);
  focusedSlug.value = slug;
  await nextTick();
  scrollBelowToolbar(document.getElementById(`thread-${slug}`), true);
}
async function moveFocus(delta: number) {
  // j/k moves only among rendered cards: threads inside collapsed day
  // groups are skipped, and navigation never changes fold state
  // (Ren, 2026-12-15).
  const list = rows.value.flatMap((r) => (r.hit ? [r.hit] : []));
  if (!list.length) return;
  const slugs = list.map((h) => threadSlug(h.thread));
  const i = focusedSlug.value ? slugs.indexOf(focusedSlug.value) : -1;
  const next = i < 0
    ? (delta > 0 ? 0 : slugs.length - 1)
    : Math.min(slugs.length - 1, Math.max(0, i + delta));
  focusedSlug.value = slugs[next];
  await nextTick();
  scrollBelowToolbar(document.getElementById(`thread-${slugs[next]}`), true);
}
function onKeydown(e: KeyboardEvent) {
  const action = shortcutAction(e);
  if (!action) return;
  switch (action.type) {
    case "escape":
      if (readingId.value) exitReading();
      else if (query.value) { query.value = ""; (document.activeElement as HTMLElement)?.blur(); }
      break;
    case "focus-search": {
      e.preventDefault();
      const input = document.getElementById("search") as HTMLInputElement | null;
      input?.focus();
      input?.select();
      break;
    }
    case "next": moveFocus(1); break;
    case "prev": moveFocus(-1); break;
    case "read": {
      const hit = visible.value.find((h) => threadSlug(h.thread) === focusedSlug.value);
      if (hit && !readingId.value) onRead(hit.thread.messages[0].id);
      break;
    }
    case "fold-all": setAllDays(false); break;
    case "unfold-all": setAllDays(true); break;
    case "last": focusEdge("last"); break;
    case "g-pending": {
      const now = Date.now();
      if (now - lastG < 600) { lastG = 0; focusEdge("first"); }
      else lastG = now;
      break;
    }
    case "theme": onCycleTheme(); break;
    case "page-up":
      e.preventDefault();
      window.scrollBy({ top: -window.innerHeight * 0.9, behavior: "smooth" });
      break;
    case "page-down":
      e.preventDefault();
      window.scrollBy({ top: window.innerHeight * 0.9, behavior: "smooth" });
      break;
    case "lang": lang.value = LANGS[action.index][0]; break;
  }
}

onMounted(async () => {
  // Publish sticky layer heights as CSS variables: toolbar and
  // filterbar heights change with wrapping / expanded tags, and the
  // layers below stick at calc() offsets from these.
  const publishHeights = () => {
    const bar = document.querySelector(".toolbar");
    const filter = document.querySelector(".filterbar");
    document.documentElement.style.setProperty(
      "--toolbar-h", `${bar?.getBoundingClientRect().height || 0}px`);
    document.documentElement.style.setProperty(
      "--filter-h", `${filter?.getBoundingClientRect().height || 0}px`);
  };
  publishHeights();
  const ro = new ResizeObserver(publishHeights);
  for (const sel of [".toolbar", ".filterbar"]) {
    const el = document.querySelector(sel);
    if (el) ro.observe(el);
  }
  lastVisit.value = parseLastVisit(localStorage.getItem(LAST_VISIT_KEY));
  localStorage.setItem(LAST_VISIT_KEY, new Date().toISOString());
  themeChoice.value = applyTheme();
  const savedWidth = localStorage.getItem("epics-width");
  applyWidth(savedWidth === "narrow" || savedWidth === "wide" ? savedWidth : "medium");
  document.title = s.value.title;
  document.addEventListener("keydown", onKeydown);
  window.addEventListener("hashchange", () => {
    const slug = parseThreadHash(location.hash);
    if (slug) showThread(slug);
  });
  index.value = await loadIndex();
  if (!index.value) {
    // Legacy/sample single-file fallback, grouped by month locally.
    const legacy = await loadLegacyDigest();
    if (legacy) {
      const grouped: Record<string, Thread[]> = {};
      for (const t of legacy.threads)
        (grouped[threadMonth(t)] ||= []).push(t);
      monthCache.value = grouped;
      index.value = {
        date: legacy.date,
        message_count: legacy.message_count,
        thread_count: legacy.thread_count,
        months: Object.keys(grouped).sort().reverse(),
      };
    }
  }
  loaded.value = true;
  const slug = parseThreadHash(location.hash);
  if (slug) showThread(slug);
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
    :months="months"
    :theme-icon="themeIcon"
    :strings="s"
    @cycle-theme="onCycleTheme"
   :days="dayList" @jump-day="jumpToDay"
    @expand-all="setAllDays(true)" @fold-all="setAllDays(false)" />
  <FilterBar
    v-model:query="query"
    v-model:sel-status="selStatus"
    v-model:sel-tag="selTag"
    v-model:sel-sort="selSort"
    :tags="allTags"
    :strings="s"
  />
  <main>
    <p v-if="readingId">
      <button class="backbtn" @click="exitReading">{{ s.back }}</button>
    </p>
    <section v-for="(section, i) in sections" :key="i" class="daygroup">
      <h3 v-if="section.divider" class="datedivider"
        :id="`day-${section.divider.dayKey}`">
        <button class="daytoggle" :aria-expanded="!section.divider.collapsed"
          @click="section.divider.dayKey && toggleDay(section.divider.dayKey)">
          {{ section.divider.collapsed ? "▸" : "▾" }} {{ section.divider.divider }}
          <span class="daycount">({{ section.divider.count }})</span>
        </button>
        <span v-if="section.divider.collapsed && section.divider.titles?.length"
          class="daypreview">
          {{ section.divider.titles.slice(0, 3).join(" · ")
             }}{{ section.divider.titles.length > 3
               ? ` · +${section.divider.titles.length - 3}` : "" }}
        </span>
      </h3>
      <ThreadCard
        v-for="hit in section.hits"
        :key="hit.thread.messages[0]?.id"
        :thread="hit.thread"
        :highlights="hit.highlights"
        :lang="lang"
        :strings="s"
        :reading="!!readingId"
        :flash="!!flashSlug && threadMatchesSlug(hit.thread, flashSlug)"
        :focused="focusedSlug === threadSlug(hit.thread)"
        :is-new="isNewThread(hit.thread, lastVisit)"
        @read="onRead"
        @filter-tag="selTag = $event"
      />
    </section>
    <p v-if="loaded && index && !visible.length">{{ query.trim() || filterActive(threadFilter) ? s.noResults : s.empty }}</p>
  </main>
  <LinkNav :strings="s" />
  <footer>
    <div>© {{ new Date().getFullYear() }} IMP-CAS Beam Feedback and Machine Protection Group · Ren Fei · Muse</div>
    <div>{{ s.disclaimer }}</div>
    <div class="shortcuts">{{ s.shortcuts }}</div>
    <div class="widthsel">
      {{ s.widthLabel }}:
      <button v-for="mode in (['narrow', 'medium', 'wide'] as const)" :key="mode"
        :class="{ on: widthMode === mode }" @click="applyWidth(mode)">
        {{ mode === "narrow" ? s.widthNarrow : mode === "wide" ? s.widthWide : s.widthMedium }}
      </button>
    </div>
    <VisitorCount :strings="s" />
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
.shortcuts { margin-top: 8px; font-size: .82rem; }
.widthsel { margin-top: 8px; font-size: .85rem; display: flex; gap: 6px;
  align-items: center; }
.widthsel button { padding: 2px 11px; border: 1px solid var(--border);
  border-radius: 999px; background: var(--surface); color: var(--muted);
  cursor: pointer; font-size: .85rem; }
.widthsel button.on { font-weight: 700; border-color: var(--accent);
  color: var(--accent); }
.daygroup { position: relative; }
.datedivider { font-size: .95rem; color: var(--muted); margin: 22px 0 12px;
  border-bottom: 1px solid var(--border); padding: 6px 0 4px;
  position: sticky; z-index: 10; background: var(--bg);
  top: calc(var(--toolbar-h, 0px) + var(--filter-h, 0px)); }
body.reading .datedivider { position: static; }
@media print { .datedivider { position: static; } }
.daytoggle { border: none; background: none; color: inherit; font: inherit;
  cursor: pointer; padding: 0; }
.daytoggle:hover { color: var(--accent); }
.daycount { font-size: .85em; }
.daypreview { display: block; font-size: .85rem; font-weight: 400;
  color: var(--muted); margin: 2px 0 0 1.1em; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
</style>
