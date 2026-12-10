<script setup lang="ts">
defineProps<{
  title: string
  description: string
}>()
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">{{ title }}</h1>
    <div class="mt-6 rounded-card bg-paper-2 p-8">
      <p class="font-medium text-ink">Nothing here yet</p>
      <p class="mt-1 text-sm text-muted">{{ description }}</p>
    </div>
  </section>
</template>
