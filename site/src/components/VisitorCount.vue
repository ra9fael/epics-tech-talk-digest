<script setup lang="ts">
import { onMounted, ref } from "vue";
import type { UiStrings } from "../i18n";
import { isCountText, shouldLoadVercount, VERCOUNT_SCRIPT } from "../lib/vercount";

defineProps<{ strings: UiStrings }>();
const show = ref(false);

onMounted(() => {
  if (!shouldLoadVercount(location.hostname, location.protocol)) return;
  const script = document.createElement("script");
  script.src = VERCOUNT_SCRIPT;
  script.defer = true;
  script.onerror = () => script.remove();
  document.head.appendChild(script);
  // Reveal the row only once Vercount actually filled a number in;
  // otherwise it stays hidden (blocked/down/slow third party).
  let tries = 0;
  const timer = setInterval(() => {
    const pv = document.getElementById("vercount_value_site_pv")?.textContent;
    const uv = document.getElementById("vercount_value_site_uv")?.textContent;
    if (isCountText(pv) || isCountText(uv)) {
      show.value = true;
      clearInterval(timer);
    } else if (++tries > 40) {
      clearInterval(timer);
    }
  }, 300);
});
</script>

<template>
  <div v-show="show" class="visits">
    {{ strings.visits }} <span id="vercount_value_site_pv"></span>
    · {{ strings.visitors }} <span id="vercount_value_site_uv"></span>
  </div>
</template>

<style scoped>
.visits { margin-top: 8px; font-size: .85rem; }
</style>
