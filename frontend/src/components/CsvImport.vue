<script setup lang="ts">
import { computed, ref } from 'vue'
import { isAxiosError } from 'axios'
import { Download, Upload } from '@lucide/vue'
import Button from 'primevue/button'
import Message from 'primevue/message'
import { readCsvFile } from '../services/csv'
import { getErrorMessage } from '../services/errors'
import type { CsvImporter, CsvImportResult } from '../types/imports'

const props = defineProps<{
  importer: CsvImporter
  columns: string
  example: string
  fileName: string
}>()

const emit = defineEmits<{ imported: [result: CsvImportResult] }>()

const SHOWN_ERRORS = 10

const input = ref<HTMLInputElement | null>(null)
const content = ref('')
const chosen = ref('')
const preview = ref<CsvImportResult | null>(null)
const done = ref<CsvImportResult | null>(null)
const busy = ref(false)
const error = ref('')

const exampleHref = computed(() => `data:text/csv;charset=utf-8,${encodeURIComponent(props.example)}`)
const hasRows = computed(() => (preview.value?.created ?? 0) + (preview.value?.updated ?? 0) > 0)

function failure(e: unknown, fallback: string) {
  if (isAxiosError(e) && typeof e.response?.data?.detail === 'string') return e.response.data.detail
  return e instanceof Error && !isAxiosError(e) ? e.message : getErrorMessage(e, fallback)
}

function reset() {
  content.value = ''
  chosen.value = ''
  preview.value = null
  error.value = ''
  if (input.value) input.value.value = ''
}

async function pick(event: Event) {
  const file = (event.target as HTMLInputElement).files?.[0]
  reset()
  done.value = null
  if (!file) return
  busy.value = true
  try {
    content.value = await readCsvFile(file)
    chosen.value = file.name
    preview.value = await props.importer(content.value, true)
  } catch (e) {
    content.value = ''
    chosen.value = ''
    error.value = failure(e, 'Could not check the file.')
  } finally {
    busy.value = false
  }
}

async function run() {
  busy.value = true
  error.value = ''
  try {
    const result = await props.importer(content.value, false)
    done.value = result
    reset()
    emit('imported', result)
  } catch (e) {
    error.value = failure(e, 'Could not import the file.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div>
    <p class="text-sm text-ink-2">
      Columns: <span class="font-medium text-ink">{{ columns }}</span
      >. Commas or semicolons both work. The file is checked first and nothing is saved until you confirm.
    </p>
    <div class="mt-3 flex flex-wrap items-center gap-3">
      <input
        ref="input"
        type="file"
        accept=".csv,.txt,text/csv,text/plain"
        class="sr-only"
        aria-label="Choose a CSV file"
        tabindex="-1"
        @change="pick"
      />
      <Button size="small" severity="secondary" label="Choose CSV file" :loading="busy && !preview" @click="input?.click()">
        <template #icon><Upload class="size-4" aria-hidden="true" /></template>
      </Button>
      <a
        :href="exampleHref"
        :download="fileName"
        class="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline"
      >
        <Download class="size-4" aria-hidden="true" />
        Download an example
      </a>
      <span v-if="chosen" class="text-sm text-ink-2">{{ chosen }}</span>
    </div>

    <Message v-if="error" severity="error" size="small" variant="simple" class="mt-3">{{ error }}</Message>

    <div v-if="preview" class="mt-4" aria-live="polite">
      <p class="text-sm text-ink">
        {{ preview.created }} new, {{ preview.updated }} to update<span v-if="preview.errors.length">, {{ preview.errors.length }} with problems that will be skipped</span>.
      </p>
      <ul v-if="preview.errors.length" class="mt-2 list-disc space-y-1 pl-5 text-sm text-ink-2">
        <li v-for="item in preview.errors.slice(0, SHOWN_ERRORS)" :key="item.row">Row {{ item.row }}: {{ item.message }}</li>
        <li v-if="preview.errors.length > SHOWN_ERRORS">and {{ preview.errors.length - SHOWN_ERRORS }} more</li>
      </ul>
      <div class="mt-3 flex gap-2">
        <Button size="small" label="Import" :disabled="!hasRows" :loading="busy" @click="run" />
        <Button size="small" label="Cancel" severity="secondary" variant="outlined" :disabled="busy" @click="reset" />
      </div>
    </div>

    <Message v-if="done" severity="success" size="small" variant="simple" class="mt-3">
      Imported: {{ done.created }} new, {{ done.updated }} updated<span v-if="done.errors.length">, {{ done.errors.length }} skipped</span>.
    </Message>
  </div>
</template>
