<script setup lang="ts">
defineProps<{
  label: string
  type?: string
  autocomplete?: string
  required?: boolean
  disabled?: boolean
}>()

const model = defineModel<string>({ required: true })
</script>

<template>
  <label class="block">
    <span class="mb-1 block text-sm font-medium text-ink-2">{{ label }}</span>
    <input
      v-model="model"
      :type="type ?? 'text'"
      :autocomplete="autocomplete"
      :spellcheck="type === 'email' ? false : undefined"
      :required="required"
      :disabled="disabled"
      class="h-9 w-full rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2 placeholder:text-muted disabled:opacity-60"
    />
  </label>
</template>
