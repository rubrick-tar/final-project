<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import PillButton from '../components/PillButton.vue'
import TextField from '../components/TextField.vue'
import { getErrorMessage } from '../services/errors'
import { useAuthStore } from '../stores/auth'

const auth = useAuthStore()
const route = useRoute()
const router = useRouter()

const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

function redirectTarget() {
  const target = route.query.redirect
  return typeof target === 'string' && target.startsWith('/') && !target.startsWith('//')
    ? target
    : '/dashboard'
}

async function submit() {
  error.value = ''
  loading.value = true
  try {
    await auth.login(email.value, password.value)
    await router.replace(redirectTarget())
  } catch (e) {
    error.value = getErrorMessage(e)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="rounded-card bg-paper-2 p-6">
    <h1 class="text-xl font-semibold tracking-tight text-ink">Sign in</h1>
    <form class="mt-5 space-y-4" @submit.prevent="submit">
      <TextField v-model="email" label="Email" type="email" autocomplete="email" required :disabled="loading" />
      <TextField
        v-model="password"
        label="Password"
        type="password"
        autocomplete="current-password"
        required
        :disabled="loading"
      />
      <p v-if="error" role="alert" class="text-sm text-error">{{ error }}</p>
      <PillButton type="submit" :loading="loading" class="w-full">Sign in</PillButton>
    </form>
    <p class="mt-5 text-center text-sm text-muted">
      No account yet?
      <RouterLink to="/register" class="font-semibold text-accent hover:text-accent-deep">Create one</RouterLink>
    </p>
  </section>
</template>
