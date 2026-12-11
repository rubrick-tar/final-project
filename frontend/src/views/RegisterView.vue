<script setup lang="ts">
import { ref } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import PillButton from '../components/PillButton.vue'
import TextField from '../components/TextField.vue'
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
    toast.push('Account created. Welcome to AI MailMate.')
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
      <TextField v-model="fullName" label="Full name (optional)" autocomplete="name" :disabled="loading" />
      <TextField v-model="email" label="Email" type="email" autocomplete="email" required :disabled="loading" />
      <div>
        <TextField
          v-model="password"
          label="Password"
          type="password"
          autocomplete="new-password"
          required
          :disabled="loading"
        />
        <p class="mt-1 text-xs text-muted">
          At least 12 characters with an uppercase letter, a lowercase letter and a digit.
        </p>
      </div>
      <p v-if="error" role="alert" class="text-sm text-error">{{ error }}</p>
      <PillButton type="submit" :loading="loading" class="w-full">Create account</PillButton>
    </form>
    <p class="mt-5 text-center text-sm text-muted">
      Already have an account?
      <RouterLink to="/login" class="font-semibold text-accent hover:text-accent-deep">Sign in</RouterLink>
    </p>
  </section>
</template>
