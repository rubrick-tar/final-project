<script setup lang="ts">
import { useAppStore } from '../stores/app'

const app = useAppStore()
</script>

<template>
  <main class="flex min-h-screen items-center justify-center bg-paper">
    <div class="text-center">
      <h1 class="text-3xl font-semibold tracking-tight text-ink">{{ app.name }}</h1>
      <p class="mt-2 text-muted">Smart assistant for your mail and tasks</p>
    </div>
  </main>
</template>
