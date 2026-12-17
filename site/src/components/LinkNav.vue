<script setup lang="ts">
import type { UiStrings } from "../i18n";

defineProps<{ strings: UiStrings }>();

const NAV: Array<[keyof UiStrings, Array<[string, string]>]> = [
  ["navOfficial", [
    ["EPICS Controls", "https://epics-controls.org"],
    ["EPICS Documentation", "https://docs.epics-controls.org/en/latest/index.html"],
    ["EPICS at Argonne (APS)", "https://epics.anl.gov/"],
  ]],
  ["navLists", [
    ["Tech-talk archive", "https://epics.anl.gov/tech-talk/"],
    ["Tech-talk subscribe (Mailman)", "https://mailman.aps.anl.gov/mailman/listinfo/tech-talk"],
    ["Digest RSS feed", "feed.xml"],
  ]],
  ["navCode", [
    ["epics-base (GitHub)", "https://github.com/epics-base/epics-base"],
    ["epics-modules (GitHub)", "https://github.com/epics-modules"],
    ["awesome-epics", "https://github.com/jacomago/awesome-epics"],
  ]],
  ["navAbout", [
    ["Source code (GitHub)", "https://github.com/ra9fael/epics-tech-talk-digest"],
    ["IMP-CAS (Institute of Modern Physics)", "https://english.imp.cas.cn/"],
  ]],
];
</script>

<template>
  <nav class="links">
    <h2>{{ strings.nav }}</h2>
    <div class="groups">
      <div v-for="[key, links] in NAV" :key="key">
        <h3>{{ strings[key] }}</h3>
        <ul>
          <li v-for="[label, url] in links" :key="url">
            <a :href="url" target="_blank" rel="noopener">{{ label }}</a>
          </li>
        </ul>
      </div>
    </div>
  </nav>
</template>

<style scoped>
nav.links { margin-top: 36px; border-top: 1px solid var(--border); padding-top: 18px; }
nav.links h2 { font-size: 1.15rem; margin: 0 0 12px; }
.groups { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 18px; }
h3 { font-size: .95rem; margin: 0 0 6px; }
ul { list-style: none; margin: 0; padding: 0; }
li { margin: 5px 0; }
body.reading nav.links { display: none; }
@media print { nav.links { display: none; } }
</style>
