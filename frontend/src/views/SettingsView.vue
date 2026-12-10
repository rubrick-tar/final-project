<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import PillButton from '../components/PillButton.vue'
import TextField from '../components/TextField.vue'
import { getErrorMessage } from '../services/errors'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'

const auth = useAuthStore()
const toast = useToastStore()

const fullName = ref('')
const loading = ref(false)
const loadError = ref('')
const saving = ref(false)
const saveError = ref('')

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
  </section>
</template>
