<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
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
      <div class="flex flex-col gap-1">
        <label for="login-email" class="text-sm font-medium text-ink-2">Email</label>
        <InputText id="login-email" v-model="email" type="email" autocomplete="email" required :disabled="loading" fluid />
      </div>
      <div class="flex flex-col gap-1">
        <label for="login-password" class="text-sm font-medium text-ink-2">Password</label>
        <Password
          v-model="password"
          input-id="login-password"
          autocomplete="current-password"
          required
          :disabled="loading"
          :feedback="false"
          toggle-mask
          fluid
        />
      </div>
      <Message v-if="error" severity="error" size="small" variant="simple">{{ error }}</Message>
      <Button type="submit" label="Sign in" :loading="loading" fluid />
    </form>
    <p class="mt-5 text-center text-sm text-muted">
      No account yet?
      <RouterLink to="/register" class="font-semibold text-accent hover:text-accent-deep">Create one</RouterLink>
    </p>
  </section>
</template>
