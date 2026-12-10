<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import PillButton from '../components/PillButton.vue'
import TextField from '../components/TextField.vue'
import { isAxiosError } from 'axios'
import { getErrorMessage } from '../services/errors'
import { validatePassword } from '../services/validation'
import { useAuthStore } from '../stores/auth'
import { useGmailStore } from '../stores/gmail'
import { useToastStore } from '../stores/toast'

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
  <section class="max-w-2xl">
    <h1 class="text-2xl font-semibold tracking-tight text-ink">Settings</h1>

    <div v-if="loading && !auth.user" class="mt-6 animate-pulse space-y-4 rounded-card bg-paper-2 p-6" aria-label="Loading profile">
      <div class="h-4 w-24 rounded-full bg-paper-3" />
      <div class="h-9 rounded-full bg-paper-3" />
      <div class="h-4 w-24 rounded-full bg-paper-3" />
      <div class="h-9 rounded-full bg-paper-3" />
    </div>

    <div v-else-if="loadError && !auth.user" class="mt-6 rounded-card bg-paper-2 p-6">
      <p role="alert" class="text-sm text-error">{{ loadError }}</p>
      <PillButton class="mt-4" :loading="loading" @click="load">Try again</PillButton>
    </div>

    <section v-else-if="auth.user" class="mt-6 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Profile</h2>
      <form class="mt-5 space-y-4" @submit.prevent="saveProfile">
        <TextField :model-value="auth.user.email" label="Email" type="email" disabled />
        <TextField v-model="fullName" label="Full name" autocomplete="name" :disabled="saving" />
        <p v-if="saveError" role="alert" class="text-sm text-error">{{ saveError }}</p>
        <PillButton type="submit" :loading="saving">Save changes</PillButton>
      </form>
    </section>

    <section class="mt-6 rounded-card bg-paper-2 p-6">
      <div class="flex items-center justify-between gap-3">
        <h2 class="text-base font-semibold text-ink">Gmail</h2>
        <PillButton :loading="connecting" @click="connectGmail">Connect Gmail</PillButton>
      </div>

      <div v-if="gmailLoading && !gmail.accounts.length" class="mt-4 animate-pulse space-y-3" aria-label="Loading accounts">
        <div class="h-4 w-2/3 rounded-full bg-paper-3" />
        <div class="h-4 w-1/2 rounded-full bg-paper-3" />
      </div>
      <div v-else-if="gmailError" class="mt-4">
        <p role="alert" class="text-sm text-error">{{ gmailError }}</p>
        <PillButton class="mt-3" :loading="gmailLoading" @click="loadGmail">Try again</PillButton>
      </div>
      <p v-else-if="!gmail.accounts.length" class="mt-4 text-sm text-ink-2">
        No Gmail accounts connected yet. Connect one to sync your mail.
      </p>
      <ul v-else class="mt-4">
        <li
          v-for="account in gmail.accounts"
          :key="account.id"
          class="flex flex-wrap items-center justify-between gap-3 border-b border-rule py-3 last:border-b-0"
        >
          <span class="min-w-0 truncate text-sm text-ink">{{ account.email_address }}</span>
          <span v-if="confirmingId === account.id" class="flex items-center gap-2">
            <PillButton :loading="disconnectingId === account.id" @click="disconnectGmail(account.id)">
              Confirm
            </PillButton>
            <button
              type="button"
              class="h-9 rounded-full px-4 text-sm font-medium text-muted hover:bg-paper-3 hover:text-ink"
              :disabled="disconnectingId === account.id"
              @click="confirmingId = null"
            >
              Cancel
            </button>
          </span>
          <button
            v-else
            type="button"
            class="h-9 rounded-full px-4 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink press hover:bg-paper-3"
            @click="confirmingId = account.id"
          >
            Disconnect
          </button>
        </li>
      </ul>
    </section>

    <section v-if="auth.user" class="mt-6 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Change password</h2>
      <form class="mt-5 space-y-4" @submit.prevent="changePassword">
        <TextField
          v-model="currentPassword"
          label="Current password"
          type="password"
          autocomplete="current-password"
          required
          :disabled="changing"
        />
        <div>
          <TextField
            v-model="newPassword"
            label="New password"
            type="password"
            autocomplete="new-password"
            required
            :disabled="changing"
          />
          <p class="mt-1 text-xs text-muted">
            At least 12 characters with an uppercase letter, a lowercase letter and a digit.
          </p>
        </div>
        <p class="text-xs text-muted">Changing your password signs you out on all devices.</p>
        <p v-if="passwordError" role="alert" class="text-sm text-error">{{ passwordError }}</p>
        <PillButton type="submit" :loading="changing">Change password</PillButton>
      </form>
    </section>
  </section>
</template>
