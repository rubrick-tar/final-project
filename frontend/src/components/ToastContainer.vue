<script setup lang="ts">
import { CircleAlert, CircleCheck, X } from '@lucide/vue'
import { useToastStore } from '../stores/toast'

const toast = useToastStore()
</script>

<template>
  <TransitionGroup
    tag="div"
    class="pointer-events-none fixed inset-x-4 bottom-4 z-50 flex flex-col items-end gap-2"
    aria-live="polite"
    enter-active-class="transition-[opacity,transform] duration-400 ease-out"
    enter-from-class="translate-y-full opacity-0"
    leave-active-class="transition-[opacity,transform] duration-200 ease-out"
    leave-to-class="translate-y-2 opacity-0"
    move-class="transition-transform duration-200 ease-out"
  >
    <div
      v-for="item in toast.toasts"
      :key="item.id"
      :role="item.kind === 'error' ? 'alert' : 'status'"
      class="pointer-events-auto flex w-full max-w-sm items-center gap-3 rounded-card bg-ink px-4 py-3 text-sm text-accent-ink"
    >
      <CircleAlert v-if="item.kind === 'error'" class="size-4 shrink-0" aria-hidden="true" />
      <CircleCheck v-else class="size-4 shrink-0" aria-hidden="true" />
      <p class="min-w-0 flex-1">{{ item.message }}</p>
      <button
        type="button"
        class="grid size-6 shrink-0 place-items-center rounded-full hover:bg-ink-2"
        aria-label="Dismiss"
        @click="toast.dismiss(item.id)"
      >
        <X class="size-4" aria-hidden="true" />
      </button>
    </div>
  </TransitionGroup>
</template>
