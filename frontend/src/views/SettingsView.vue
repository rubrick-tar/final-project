<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import Checkbox from 'primevue/checkbox'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import { isAxiosError } from 'axios'
import { getErrorMessage } from '../services/errors'
import { validatePassword } from '../services/validation'
import { useAuthStore } from '../stores/auth'
import { useGmailStore } from '../stores/gmail'
import { useToastStore } from '../stores/toast'
import { SYNC_SCHEDULES, type ConnectedAccount, type SyncSchedule } from '../types/gmail'

const auth = useAuthStore()
const toast = useToastStore()
const gmail = useGmailStore()
const route = useRoute()
const router = useRouter()

const gmailLoading = ref(false)
const gmailError = ref('')
const connecting = ref(false)
const confirmingId = ref<string | null>(null)
const disconnectingId = ref<string | null>(null)
const savingSyncId = ref<string | null>(null)

function lastSynced(account: ConnectedAccount) {
  return account.last_synced_at
    ? new Date(account.last_synced_at).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })
    : 'Never'
}

async function changeSync(account: ConnectedAccount, schedule: SyncSchedule, autoScan: boolean) {
  savingSyncId.value = account.id
  try {
    await gmail.saveSync(account.id, schedule, autoScan)
    toast.push('Automatic sync settings saved.')
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not save the sync settings.'), 'error')
  } finally {
    savingSyncId.value = null
  }
}

const fullName = ref('')
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const saveError = ref('')

const currentPassword = ref('')
const newPassword = ref('')
const changing = ref(false)
const passwordError = ref('')

watch(
  () => auth.user,
  (user) => {
    fullName.value = user?.full_name ?? ''
  },
  { immediate: true },
)

async function load() {
  loading.value = true
  loadError.value = ''
  try {
    await auth.fetchUser()
  } catch (e) {
    loadError.value = getErrorMessage(e, 'Could not load your profile.')
  } finally {
    loading.value = false
  }
}

async function changePassword() {
  passwordError.value = ''
  if (newPassword.value === currentPassword.value) {
    passwordError.value = 'New password must be different from the current one.'
    return
  }
  const problem = validatePassword(newPassword.value)
  if (problem) {
    passwordError.value = problem
    return
  }
  changing.value = true
  try {
    await auth.changePassword(currentPassword.value, newPassword.value)
    toast.push('Password changed. Sign in with your new password.')
  } catch (e) {
    passwordError.value = getErrorMessage(e)
  } finally {
    changing.value = false
  }
}

async function saveProfile() {
  saveError.value = ''
  saving.value = true
  try {
    await auth.updateProfile(fullName.value.trim() || null)
    toast.push('Profile saved.')
  } catch (e) {
    saveError.value = getErrorMessage(e)
  } finally {
    saving.value = false
  }
}

async function loadGmail() {
  gmailLoading.value = true
  gmailError.value = ''
  try {
    await gmail.load()
  } catch (e) {
    gmailError.value = getErrorMessage(e, 'Could not load connected accounts.')
  } finally {
    gmailLoading.value = false
  }
}

async function connectGmail() {
  connecting.value = true
  try {
    window.location.assign(await gmail.authorizeUrl())
  } catch (e) {
    connecting.value = false
    const unavailable = isAxiosError(e) && e.response?.status === 503
    toast.push(
      unavailable ? 'Gmail connection is not configured on the server.' : getErrorMessage(e),
      'error',
    )
  }
}

async function disconnectGmail(id: string) {
  disconnectingId.value = id
  try {
    await gmail.disconnect(id)
    toast.push('Gmail account disconnected.')
  } catch (e) {
    toast.push(getErrorMessage(e), 'error')
  } finally {
    disconnectingId.value = null
    confirmingId.value = null
  }
}

onMounted(() => {
  if (!auth.user) load()
  loadGmail()
  const result = route.query.gmail
  if (result === 'connected') toast.push('Gmail account connected.')
  else if (result === 'error') toast.push('Could not connect Gmail. Try again.', 'error')
  if (result) router.replace({ query: {} })
})
</script>

<template>
  <section>
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Settings</h1>

    <div class="mt-6 grid items-start gap-6 min-[60rem]:grid-cols-2">
    <div class="space-y-6">
    <div v-if="loading && !auth.user" class="space-y-4 rounded-card bg-paper-2 p-6" aria-label="Loading profile">
      <Skeleton width="6rem" height="1rem" />
      <Skeleton height="2.25rem" borderRadius="999px" />
      <Skeleton width="6rem" height="1rem" />
      <Skeleton height="2.25rem" borderRadius="999px" />
    </div>

    <div v-else-if="loadError && !auth.user" class="rounded-card bg-paper-2 p-6">
      <Message severity="error" size="small" variant="simple">{{ loadError }}</Message>
      <Button class="mt-4" label="Try again" :loading="loading" @click="load" />
    </div>

    <section v-else-if="auth.user" class="rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Profile</h2>
      <form class="mt-5 space-y-4" @submit.prevent="saveProfile">
        <div class="flex flex-col gap-1">
          <label for="settings-email" class="text-sm font-medium text-ink-2">Email</label>
          <InputText id="settings-email" :model-value="auth.user.email" type="email" disabled fluid />
        </div>
        <div class="flex flex-col gap-1">
          <label for="settings-name" class="text-sm font-medium text-ink-2">Full name</label>
          <InputText id="settings-name" v-model="fullName" autocomplete="name" :disabled="saving" fluid />
        </div>
        <Message v-if="saveError" severity="error" size="small" variant="simple">{{ saveError }}</Message>
        <Button type="submit" label="Save changes" :loading="saving" />
      </form>
    </section>

    <section v-if="auth.user" class="rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Change password</h2>
      <form class="mt-5 space-y-4" @submit.prevent="changePassword">
        <div class="flex flex-col gap-1">
          <label for="settings-current-password" class="text-sm font-medium text-ink-2">Current password</label>
          <Password
            v-model="currentPassword"
            input-id="settings-current-password"
            autocomplete="current-password"
            required
            :disabled="changing"
            :feedback="false"
            toggle-mask
            fluid
          />
        </div>
        <div class="flex flex-col gap-1">
          <label for="settings-new-password" class="text-sm font-medium text-ink-2">New password</label>
          <Password
            v-model="newPassword"
            input-id="settings-new-password"
            autocomplete="new-password"
            required
            :disabled="changing"
            :feedback="false"
            toggle-mask
            fluid
          />
          <small class="text-xs text-muted">
            At least 12 characters with an uppercase letter, a lowercase letter and a digit.
          </small>
        </div>
        <p class="text-xs text-muted">Changing your password signs you out on all devices.</p>
        <Message v-if="passwordError" severity="error" size="small" variant="simple">{{ passwordError }}</Message>
        <Button type="submit" label="Change password" :loading="changing" />
      </form>
    </section>
    </div>

    <div class="space-y-6">
    <section class="rounded-card bg-paper-2 p-6">
      <div class="flex items-center justify-between gap-3">
        <h2 class="text-base font-semibold text-ink">Gmail</h2>
        <Button label="Connect" class="w-36" :loading="connecting" @click="connectGmail" />
      </div>

      <div v-if="gmailLoading && !gmail.accounts.length" class="mt-4 space-y-3" aria-label="Loading accounts">
        <Skeleton width="66%" height="1rem" />
        <Skeleton width="50%" height="1rem" />
      </div>
      <div v-else-if="gmailError" class="mt-4">
        <Message severity="error" size="small" variant="simple">{{ gmailError }}</Message>
        <Button class="mt-3" label="Try again" :loading="gmailLoading" @click="loadGmail" />
      </div>
      <p v-else-if="!gmail.accounts.length" class="mt-4 text-sm text-ink-2">
        No Gmail accounts connected yet. Connect one to sync your mail.
      </p>
      <ul v-else class="mt-4">
        <li v-for="account in gmail.accounts" :key="account.id" class="border-b border-rule py-3 last:border-b-0">
          <div class="flex flex-wrap items-center justify-between gap-3">
          <span class="min-w-0 truncate text-sm text-ink">{{ account.email_address }}</span>
          <span v-if="confirmingId === account.id" class="flex items-center gap-2">
            <Button
              label="Confirm"
              class="w-36"
              :loading="disconnectingId === account.id"
              @click="disconnectGmail(account.id)"
            />
            <Button
              label="Cancel"
              class="w-36"
              severity="secondary"
              variant="outlined"
              :disabled="disconnectingId === account.id"
              @click="confirmingId = null"
            />
          </span>
          <Button v-else label="Disconnect" class="w-36" severity="secondary" variant="outlined" @click="confirmingId = account.id" />
          </div>
          <div class="mt-3 flex flex-wrap items-end gap-x-4 gap-y-3">
            <div class="flex flex-col gap-1">
              <label :for="`sync-${account.id}`" class="text-sm font-medium text-ink-2">Automatic sync</label>
              <Select
                :model-value="account.sync_schedule"
                :input-id="`sync-${account.id}`"
                :options="SYNC_SCHEDULES"
                option-label="label"
                option-value="value"
                size="small"
                class="w-60"
                :disabled="savingSyncId === account.id"
                @update:model-value="(value: SyncSchedule) => changeSync(account, value, account.auto_scan)"
              />
            </div>
            <div class="flex items-center gap-2 pb-2">
              <Checkbox
                :model-value="account.auto_scan"
                :input-id="`scan-${account.id}`"
                binary
                :disabled="account.sync_schedule === 'off' || savingSyncId === account.id"
                @update:model-value="(value: boolean) => changeSync(account, account.sync_schedule, value)"
              />
              <label :for="`scan-${account.id}`" class="text-sm text-ink-2">Scan new emails automatically</label>
            </div>
          </div>
          <p class="mt-2 text-xs text-muted">
            Last synced: {{ lastSynced(account) }}. Scanning uses the AI model, so it spends tokens.
          </p>
          <Message v-if="account.sync_error" severity="error" size="small" variant="simple" class="mt-1">
            Automatic sync is paused. {{ account.sync_error }} Syncing manually or saving these settings resumes it.
          </Message>
        </li>
      </ul>
    </section>

    <section class="rounded-card bg-paper-2 p-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-semibold text-ink">Warranty rules</h2>
          <p class="mt-1 text-sm text-ink-2">Set how long the warranty lasts for each product or product category.</p>
        </div>
        <Button label="Add rules" class="w-36" @click="router.push('/settings/warranty-rules')" />
      </div>
    </section>

    <section class="rounded-card bg-paper-2 p-6">
      <div class="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 class="text-base font-semibold text-ink">Sales registry</h2>
          <p class="mt-1 text-sm text-ink-2">Import what you have sold so purchases are verified by serial number.</p>
        </div>
        <Button label="Open registry" class="w-36" @click="router.push('/settings/sales-registry')" />
      </div>
    </section>
    </div>
    </div>
  </section>
</template>
