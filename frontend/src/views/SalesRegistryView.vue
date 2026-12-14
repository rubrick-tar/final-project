<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { RouterLink } from 'vue-router'
import { ArrowLeft, Trash2 } from '@lucide/vue'
import Button from 'primevue/button'
import Column from 'primevue/column'
import DataTable from 'primevue/datatable'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Skeleton from 'primevue/skeleton'
import CsvImport from '../components/CsvImport.vue'
import { getErrorMessage } from '../services/errors'
import { PAGE_SIZE, useSalesStore } from '../stores/sales'
import { useToastStore } from '../stores/toast'

const store = useSalesStore()
const toast = useToastStore()

const search = ref('')
const removingId = ref('')

const first = computed(() => (store.total === 0 ? 0 : store.offset + 1))
const last = computed(() => store.offset + store.records.length)
const hasPrevious = computed(() => store.offset > 0)
const hasNext = computed(() => store.offset + PAGE_SIZE < store.total)

const example =
  'serial_number,product,model,sold_on,channel,order_number,customer_email\n' +
  'SN-10045,Laser printer,HL-1110,2026-03-15,web shop,A-1001,\n' +
  'KT-2002,Electric kettle,K-200,2026-04-02,marketplace,A-1002,\n'

function clearSearch() {
  search.value = ''
  store.search('')
}

async function remove(id: string) {
  removingId.value = id
  try {
    await store.remove(id)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not delete the record.'), 'error')
  } finally {
    removingId.value = ''
  }
}

onMounted(() => store.load())
</script>

<template>
  <section class="mx-auto max-w-5xl">
    <RouterLink to="/settings" class="inline-flex items-center gap-1 text-sm font-semibold text-accent hover:underline">
      <ArrowLeft class="size-4" aria-hidden="true" />
      Settings
    </RouterLink>
    <h1 class="mt-3 text-2xl font-semibold tracking-tight text-ink">Sales registry</h1>
    <p class="mt-1 text-sm text-ink-2">
      Import the products you have sold. When a customer writes about a serial number from this list, the purchase date
      comes from your records instead of the email, and the sale counts as proof of purchase. If the email disagrees
      with the registry, the case is sent to manual review.
    </p>

    <section class="mt-6 rounded-card bg-paper-2 p-6" aria-label="Import sales">
      <h2 class="text-base font-semibold text-ink">Import from CSV</h2>
      <CsvImport
        class="mt-3"
        :importer="store.importCsv"
        columns="serial_number, product, sold_on (required); model, channel, order_number, customer_email (optional)"
        :example="example"
        file-name="sales-registry-example.csv"
      />
    </section>

    <section class="mt-6 rounded-card bg-paper-2 p-6" aria-label="Registry records">
      <form class="flex flex-wrap items-end gap-3" role="search" @submit.prevent="store.search(search)">
        <div class="flex min-w-48 flex-1 flex-col gap-1">
          <label for="registry-search" class="text-sm font-medium text-ink-2">Search by serial number, product or order</label>
          <InputText id="registry-search" v-model="search" size="small" autocomplete="off" maxlength="100" fluid />
        </div>
        <Button type="submit" label="Search" size="small" :loading="store.loading" />
        <Button
          v-if="store.query"
          label="Clear"
          size="small"
          severity="secondary"
          variant="text"
          @click="clearSearch"
        />
      </form>

      <div v-if="store.loading && !store.records.length" class="mt-4 space-y-3" aria-label="Loading the sales registry">
        <Skeleton width="66%" height="1rem" />
        <Skeleton width="50%" height="1rem" />
      </div>
      <div v-else-if="store.error && !store.records.length" class="mt-4">
        <Message severity="error" size="small" variant="simple">{{ store.error }}</Message>
        <Button class="mt-3" label="Try again" :loading="store.loading" @click="store.load()" />
      </div>
      <p v-else-if="!store.total && !store.query" class="mt-4 text-sm text-ink-2">
        The registry is empty. Import a CSV file to start verifying purchases.
      </p>
      <p v-else-if="!store.total" class="mt-4 text-sm text-ink-2">Nothing matches the search.</p>
      <template v-else>
        <p class="mt-4 text-sm text-ink-2" aria-live="polite">Showing {{ first }}-{{ last }} of {{ store.total }}</p>
        <DataTable :value="store.records" data-key="id" class="mt-2" aria-label="Sales registry">
          <Column field="serial_number" header="Serial number" />
          <Column field="product" header="Product" />
          <Column header="Model">
            <template #body="{ data }">{{ data.model ?? '' }}</template>
          </Column>
          <Column field="sold_on" header="Sold" />
          <Column header="Channel">
            <template #body="{ data }">{{ data.channel ?? '' }}</template>
          </Column>
          <Column header="Order">
            <template #body="{ data }">{{ data.order_number ?? '' }}</template>
          </Column>
          <Column header="">
            <template #body="{ data }">
              <Button
                severity="secondary"
                variant="text"
                rounded
                :loading="removingId === data.id"
                :aria-label="`Delete record ${data.serial_number}`"
                @click="remove(data.id)"
              >
                <template #icon><Trash2 class="size-4" aria-hidden="true" /></template>
              </Button>
            </template>
          </Column>
        </DataTable>
        <div class="mt-3 flex gap-2">
          <Button label="Previous" size="small" severity="secondary" variant="outlined" :disabled="!hasPrevious || store.loading" @click="store.goTo(store.offset - PAGE_SIZE)" />
          <Button label="Next" size="small" severity="secondary" variant="outlined" :disabled="!hasNext || store.loading" @click="store.goTo(store.offset + PAGE_SIZE)" />
        </div>
      </template>
    </section>
  </section>
</template>
