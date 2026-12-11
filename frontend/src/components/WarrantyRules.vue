<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { Trash2 } from '@lucide/vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputNumber from 'primevue/inputnumber'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import { getErrorMessage } from '../services/errors'
import { useToastStore } from '../stores/toast'
import { useWarrantyStore } from '../stores/warranty'

const store = useWarrantyStore()
const toast = useToastStore()

const product = ref('')
const months = ref<number | null>(12)
const adding = ref(false)
const addError = ref('')
const removingId = ref('')

async function add() {
  const name = product.value.trim()
  if (!name || !months.value) {
    addError.value = 'Enter a product and the warranty length in months.'
    return
  }
  adding.value = true
  addError.value = ''
  try {
    await store.add(name, months.value)
    product.value = ''
  } catch (e) {
    addError.value = getErrorMessage(e, 'Could not add the rule.')
  } finally {
    adding.value = false
  }
}

async function remove(id: string) {
  removingId.value = id
  try {
    await store.remove(id)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not delete the rule.'), 'error')
  } finally {
    removingId.value = ''
  }
}

onMounted(() => store.load())
</script>

<template>
  <section class="mt-6 rounded-card bg-paper-2 p-6">
    <h2 class="text-base font-semibold text-ink">Warranty rules</h2>
    <p class="mt-1 text-sm text-ink-2">Set how long the warranty lasts for each product or product category.</p>

    <form class="mt-4 flex flex-wrap items-end gap-3" @submit.prevent="add">
      <div class="flex min-w-48 flex-1 flex-col gap-1">
        <label for="rule-product" class="text-sm font-medium text-ink-2">Product or category</label>
        <InputText id="rule-product" v-model="product" maxlength="255" autocomplete="off" fluid />
      </div>
      <div class="flex flex-col gap-1">
        <label for="rule-months" class="text-sm font-medium text-ink-2">Months</label>
        <InputNumber v-model="months" input-id="rule-months" :min="1" :max="120" show-buttons class="w-36" />
      </div>
      <Button type="submit" label="Add rule" :loading="adding" />
    </form>
    <Message v-if="addError" severity="error" size="small" variant="simple" class="mt-2">{{ addError }}</Message>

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
    <DataTable v-else :value="store.rules" data-key="id" class="mt-4" aria-label="Warranty rules">
      <Column field="product" header="Product or category" />
      <Column header="Warranty">
        <template #body="{ data }">{{ data.months }} {{ data.months === 1 ? 'month' : 'months' }}</template>
      </Column>
      <Column header="">
        <template #body="{ data }">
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
        </template>
      </Column>
    </DataTable>
  </section>
</template>
