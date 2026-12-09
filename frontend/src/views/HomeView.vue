<script setup lang="ts">
import { useAppStore } from '../stores/app'

const app = useAppStore()
</script>

<template>
  <main class="flex min-h-screen items-center justify-center bg-slate-50">
    <div class="text-center">
      <h1 class="text-3xl font-semibold text-slate-900">{{ app.name }}</h1>
      <p class="mt-2 text-slate-500">Розумний помічник для пошти та завдань</p>
    </div>
  </main>
</template>
