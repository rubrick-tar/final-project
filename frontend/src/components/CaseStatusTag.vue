<script setup lang="ts">
import { computed } from 'vue'
import Tag from 'primevue/tag'

const props = defineProps<{ value: string | null; kind: 'status' | 'warranty' }>()

const severity = computed(() => {
  const v = props.value
  if (!v) return 'secondary'
  if (['Approved', 'Resolved', 'Potentially Eligible'].includes(v)) return 'success'
  if (['Rejected', 'Expired'].includes(v)) return 'danger'
  if (['Waiting for Information', 'Insufficient Information', 'Requires Manual Review'].includes(v)) return 'warn'
  if (['New', 'Under Review', 'In Repair'].includes(v)) return 'info'
  return 'secondary'
})
</script>

<template>
  <Tag :value="value ?? 'Not checked'" :severity="severity" rounded :data-kind="kind" />
</template>
