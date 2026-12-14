<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ArrowLeft, Pencil, Trash2 } from '@lucide/vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import CsvImport from '../components/CsvImport.vue'
import { getErrorMessage } from '../services/errors'
import { useToastStore } from '../stores/toast'
import { filterRules, useWarrantyStore } from '../stores/warranty'
import type { WarrantyRule } from '../types/warranty'

const rulesExample = 'product,months\nLaser printer,24\nLaptop,12\nHeadphones,6\n'

const store = useWarrantyStore()
const toast = useToastStore()

const product = ref('')
const months = ref<number | null>(12)
const editingId = ref('')
const saving = ref(false)
const formError = ref('')
const removingId = ref('')

const query = ref('')
const minMonths = ref<number | null>(null)
const maxMonths = ref<number | null>(null)

const visible = computed(() => filterRules(store.rules, query.value, minMonths.value, maxMonths.value))
const filtering = computed(() => query.value.trim() !== '' || minMonths.value !== null || maxMonths.value !== null)

function startEdit(rule: WarrantyRule) {
  editingId.value = rule.id
  product.value = rule.product
  months.value = rule.months
  formError.value = ''
  document.getElementById('rule-product')?.focus()
}

function resetForm() {
  editingId.value = ''
  product.value = ''
  months.value = 12
  formError.value = ''
}

function clearFilters() {
  query.value = ''
  minMonths.value = null
  maxMonths.value = null
}

async function save() {
  const name = product.value.trim()
  if (!name || !months.value) {
    formError.value = 'Enter a product and the warranty length in months.'
    return
  }
  saving.value = true
  formError.value = ''
  try {
    if (editingId.value) {
      await store.update(editingId.value, name, months.value)
      toast.push('Rule updated.')
      resetForm()
    } else {
      await store.add(name, months.value)
      product.value = ''
    }
  } catch (e) {
    formError.value = getErrorMessage(e, editingId.value ? 'Could not update the rule.' : 'Could not add the rule.')
  } finally {
    saving.value = false
  }
}

async function remove(id: string) {
  removingId.value = id
  try {
    await store.remove(id)
    if (editingId.value === id) resetForm()
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not delete the rule.'), 'error')
  } finally {
    removingId.value = ''
  }
}

onMounted(() => store.load())
</script>

<template>
  <section class="mx-auto max-w-3xl">
    <RouterLink to="/settings" class="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">
      <ArrowLeft class="size-4" aria-hidden="true" />
      Settings
    </RouterLink>
    <h1 class="mt-3 text-2xl font-semibold tracking-tight text-ink">Warranty rules</h1>
    <p class="mt-1 text-sm text-ink-2">
      Set how long the warranty lasts for each product or product category. When several rules match a product, the
      most specific one (the longest name) is used.
    </p>

    <section class="mt-6 rounded-card bg-paper-2 p-6" aria-label="Rule form">
      <h2 class="text-base font-semibold text-ink">{{ editingId ? 'Edit rule' : 'Add a rule' }}</h2>
      <form class="mt-4 flex flex-wrap items-end gap-3" @submit.prevent="save">
        <div class="flex min-w-48 flex-1 flex-col gap-1">
          <label for="rule-product" class="text-sm font-medium text-ink-2">Product or category</label>
          <InputText id="rule-product" v-model="product" size="small" maxlength="255" autocomplete="off" fluid />
        </div>
        <div class="flex flex-col gap-1">
          <label for="rule-months" class="text-sm font-medium text-ink-2">Months</label>
          <InputNumber v-model="months" input-id="rule-months" size="small" :min="1" :max="120" show-buttons fluid class="w-24" />
        </div>
        <Button type="submit" :label="editingId ? 'Save changes' : 'Add rule'" size="small" class="w-32" :loading="saving" />
        <Button v-if="editingId" label="Cancel" size="small" severity="secondary" variant="outlined" :disabled="saving" @click="resetForm" />
      </form>
      <Message v-if="formError" severity="error" size="small" variant="simple" class="mt-2">{{ formError }}</Message>
    </section>

    <section class="mt-6 rounded-card bg-paper-2 p-6" aria-label="Import rules">
      <h2 class="text-base font-semibold text-ink">Import from CSV</h2>
      <CsvImport
        class="mt-3"
        :importer="store.importCsv"
        columns="product, months"
        :example="rulesExample"
        file-name="warranty-rules-example.csv"
      />
    </section>

    <section class="mt-6 rounded-card bg-paper-2 p-6" aria-label="Your rules">
      <div class="flex flex-wrap items-end gap-3" role="search">
        <div class="flex min-w-48 flex-1 flex-col gap-1">
          <label for="filter-query" class="text-sm font-medium text-ink-2">Search by name</label>
          <InputText id="filter-query" v-model="query" size="small" autocomplete="off" fluid />
        </div>
        <div class="flex flex-col gap-1">
          <label for="filter-min" class="text-sm font-medium text-ink-2">From (months)</label>
          <InputNumber v-model="minMonths" input-id="filter-min" size="small" :min="1" :max="120" fluid class="w-24" />
        </div>
        <div class="flex flex-col gap-1">
          <label for="filter-max" class="text-sm font-medium text-ink-2">To (months)</label>
          <InputNumber v-model="maxMonths" input-id="filter-max" size="small" :min="1" :max="120" fluid class="w-24" />
        </div>
        <Button v-if="filtering" label="Clear filters" size="small" severity="secondary" variant="text" @click="clearFilters" />
      </div>

      <div v-if="store.loading && !store.rules.length" class="mt-4 space-y-3" aria-label="Loading warranty rules">
        <Skeleton width="66%" height="1rem" />
        <Skeleton width="50%" height="1rem" />
      </div>
      <div v-else-if="store.error && !store.rules.length" class="mt-4">
        <Message severity="error" size="small" variant="simple">{{ store.error }}</Message>
        <Button class="mt-3" label="Try again" :loading="store.loading" @click="store.load()" />
      </div>
      <p v-else-if="!store.rules.length" class="mt-4 text-sm text-ink-2">
        No rules yet. Without a rule, warranty checks ask for a manual review.
      </p>
      <p v-else-if="!visible.length" class="mt-4 text-sm text-ink-2">No rules match the filters.</p>
      <template v-else>
        <p class="mt-4 text-sm text-ink-2" aria-live="polite">
          Showing {{ visible.length }} of {{ store.rules.length }}
        </p>
        <DataTable :value="visible" data-key="id" class="mt-2" aria-label="Warranty rules">
          <Column field="product" header="Product or category" />
          <Column header="Warranty">
            <template #body="{ data }">{{ data.months }} {{ data.months === 1 ? 'month' : 'months' }}</template>
          </Column>
          <Column header="">
            <template #body="{ data }">
              <span class="flex justify-end gap-1">
                <Button
                  severity="secondary"
                  variant="text"
                  rounded
                  :aria-label="`Edit rule ${data.product}`"
                  @click="startEdit(data)"
                >
                  <template #icon><Pencil class="size-4" aria-hidden="true" /></template>
                </Button>
                <Button
                  severity="secondary"
                  variant="text"
                  rounded
                  :loading="removingId === data.id"
                  :aria-label="`Delete rule ${data.product}`"
                  @click="remove(data.id)"
                >
                  <template #icon><Trash2 class="size-4" aria-hidden="true" /></template>
                </Button>
              </span>
            </template>
          </Column>
        </DataTable>
      </template>
    </section>
  </section>
</template>
