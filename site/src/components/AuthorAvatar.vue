<script setup lang="ts">
import { computed } from "vue";
import { authorColor, authorInitials } from "../lib/time";

const props = defineProps<{ author: string; small?: boolean }>();
const initials = computed(() => authorInitials(props.author));
const color = computed(() => authorColor(props.author));
</script>

<template>
  <span class="avatar" :class="{ small }" :style="{ background: color }" aria-hidden="true">
    {{ initials }}
  </span>
</template>

<style scoped>
.avatar { display: inline-flex; align-items: center; justify-content: center;
  width: 26px; height: 26px; border-radius: 50%; color: #fff;
  font-size: .68rem; font-weight: 700; flex: none; vertical-align: middle; }
.avatar.small { width: 20px; height: 20px; font-size: .58rem; }
</style>
