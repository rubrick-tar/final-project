<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import Button from 'primevue/button'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Password from 'primevue/password'
import { getErrorMessage } from '../services/errors'
import { validatePassword } from '../services/validation'
import { useAuthStore } from '../stores/auth'
import { useToastStore } from '../stores/toast'

const auth = useAuthStore()
const router = useRouter()
const toast = useToastStore()

const fullName = ref('')
const email = ref('')
const password = ref('')
const loading = ref(false)
const error = ref('')

async function submit() {
  error.value = validatePassword(password.value) ?? ''
  if (error.value) return
  loading.value = true
  try {
    await auth.register({
      email: email.value,
      password: password.value,
      full_name: fullName.value.trim() || null,
    })
    toast.push('Account created. Welcome to WarrantyDesk.')
    await router.replace('/dashboard')
  } catch (e) {
    error.value = getErrorMessage(e)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <section class="rounded-card bg-paper-2 p-6">
    <h1 class="text-xl font-semibold tracking-tight text-ink">Create account</h1>
    <form class="mt-5 space-y-4" @submit.prevent="submit">
      <div class="flex flex-col gap-1">
        <label for="register-name" class="text-sm font-medium text-ink-2">Full name (optional)</label>
        <InputText id="register-name" v-model="fullName" autocomplete="name" :disabled="loading" fluid />
      </div>
      <div class="flex flex-col gap-1">
        <label for="register-email" class="text-sm font-medium text-ink-2">Email</label>
        <InputText id="register-email" v-model="email" type="email" autocomplete="email" required :disabled="loading" fluid />
      </div>
      <div class="flex flex-col gap-1">
        <label for="register-password" class="text-sm font-medium text-ink-2">Password</label>
        <Password
          v-model="password"
          input-id="register-password"
          autocomplete="new-password"
          required
          :disabled="loading"
          :feedback="false"
          toggle-mask
          fluid
        />
        <small class="text-xs text-muted">
          At least 12 characters with an uppercase letter, a lowercase letter and a digit.
        </small>
      </div>
      <Message v-if="error" severity="error" size="small" variant="simple">{{ error }}</Message>
      <Button type="submit" label="Create account" :loading="loading" fluid />
    </form>
    <p class="mt-5 text-center text-sm text-muted">
      Already have an account?
      <RouterLink to="/login" class="font-semibold text-accent hover:text-accent-deep">Sign in</RouterLink>
    </p>
  </section>
</template>
