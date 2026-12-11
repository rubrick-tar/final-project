<script setup lang="ts">
import { computed } from 'vue'

const props = defineProps<{
  items: { label: string; value: number }[]
}>()

const max = computed(() => Math.max(1, ...props.items.map((item) => item.value)))
</script>

<template>
  <ul class="space-y-2">
    <li v-for="item in items" :key="item.label" class="grid grid-cols-[7rem_1fr_2.5rem] items-center gap-3 text-sm">
      <span class="text-ink-2">{{ item.label }}</span>
      <span class="h-2 rounded-full bg-paper-3" aria-hidden="true">
        <span class="block h-2 rounded-full bg-accent" :style="{ width: `${(item.value / max) * 100}%` }" />
      </span>
      <span class="text-right font-semibold tabular-nums text-ink">{{ item.value }}</span>
    </li>
  </ul>
</template>
