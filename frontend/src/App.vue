<script setup lang="ts">
import { watch } from 'vue'
import { RouterView, useRoute, useRouter } from 'vue-router'
import AppLayout from './layouts/AppLayout.vue'
import AuthLayout from './layouts/AuthLayout.vue'
import ToastContainer from './components/ToastContainer.vue'
import { useAuthStore } from './stores/auth'

const route = useRoute()
const router = useRouter()
const auth = useAuthStore()

watch(
  () => auth.isAuthenticated,
  (authenticated) => {
    if (!authenticated && !route.meta.public) router.push({ name: 'login' })
  },
)
</script>

<template>
  <AuthLayout v-if="route.meta.public">
    <RouterView />
  </AuthLayout>
  <AppLayout v-else />
  <ToastContainer />
</template>
