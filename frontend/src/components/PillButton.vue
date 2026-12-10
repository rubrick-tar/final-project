<script setup lang="ts">
import { LoaderCircle } from '@lucide/vue'

defineProps<{
  type?: 'button' | 'submit'
  loading?: boolean
  disabled?: boolean
}>()
</script>

<template>
  <button
    :type="type ?? 'button'"
    :disabled="disabled || loading"
    class="inline-flex h-9 items-center justify-center gap-2 rounded-full bg-accent px-5 text-sm font-semibold text-accent-ink transition-colors hover:bg-accent-deep disabled:opacity-60"
  >
    <LoaderCircle v-if="loading" class="size-4 animate-spin" aria-hidden="true" />
    <slot />
  </button>
</template>
