<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import PillButton from '../components/PillButton.vue'
import TextField from '../components/TextField.vue'
import { getErrorMessage } from '../services/errors'
import { validatePassword } from '../services/validation'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'

const auth = useAuthStore()
const toast = useToastStore()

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

onMounted(() => {
  if (!auth.user) load()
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
