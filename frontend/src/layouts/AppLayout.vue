<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import {
  CalendarClock,
  ChartColumn,
  Inbox,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu,
  Settings,
  Sparkles,
  X,
} from '@lucide/vue'
import { useAuthStore } from '../stores/auth'

const navItems = [
  { to: '/dashboard', label: 'Dashboard', icon: LayoutDashboard },
  { to: '/inbox', label: 'Inbox', icon: Inbox },
  { to: '/assistant', label: 'Assistant', icon: Sparkles },
  { to: '/tasks', label: 'Tasks', icon: ListChecks },
  { to: '/follow-ups', label: 'Follow-ups', icon: CalendarClock },
  { to: '/analytics', label: 'Analytics', icon: ChartColumn },
  { to: '/settings', label: 'Settings', icon: Settings },
]

const menuOpen = ref(false)
const auth = useAuthStore()

function signOut() {
  auth.logout().catch(() => {})
}

function closeOnEscape(event: KeyboardEvent) {
  if (event.key === 'Escape') menuOpen.value = false
}

onMounted(() => window.addEventListener('keydown', closeOnEscape))
onBeforeUnmount(() => window.removeEventListener('keydown', closeOnEscape))
</script>

<template>
  <div class="min-h-screen">
    <a
      href="#main"
      class="sr-only z-50 rounded-full bg-accent px-4 py-2 text-sm font-semibold text-accent-ink focus:not-sr-only focus:fixed focus:left-4 focus:top-2"
    >
      Skip to content
    </a>
    <header class="sticky top-0 z-30 flex h-14 items-center gap-3 border-b border-rule bg-paper px-4">
      <button
        type="button"
        class="grid size-9 place-items-center rounded-full text-ink hover:bg-paper-3 min-[60rem]:hidden"
        aria-label="Toggle navigation"
        :aria-expanded="menuOpen"
        aria-controls="app-sidebar"
        @click="menuOpen = !menuOpen"
      >
        <X v-if="menuOpen" class="size-5" aria-hidden="true" />
        <Menu v-else class="size-5" aria-hidden="true" />
      </button>
      <RouterLink to="/dashboard" class="text-base font-semibold tracking-tight text-ink">AI MailMate</RouterLink>
      <button
        type="button"
        class="ml-auto inline-flex h-9 items-center gap-2 rounded-full px-3 text-sm font-medium text-muted hover:bg-paper-3 hover:text-ink"
        @click="signOut"
      >
        <LogOut class="size-4" aria-hidden="true" />
        Sign out
      </button>
    </header>

    <div class="flex">
      <Transition
        enter-active-class="transition-opacity duration-200 ease-out"
        enter-from-class="opacity-0"
        leave-active-class="transition-opacity duration-150 ease-out"
        leave-to-class="opacity-0"
      >
        <div
          v-if="menuOpen"
          class="fixed inset-0 top-14 z-10 bg-ink/20 min-[60rem]:hidden"
          aria-hidden="true"
          @click="menuOpen = false"
        />
      </Transition>
      <aside
        id="app-sidebar"
        :class="[
          'w-60 shrink-0 border-r border-rule bg-paper p-4',
          'max-[60rem]:fixed max-[60rem]:inset-y-14 max-[60rem]:left-0 max-[60rem]:z-20 max-[60rem]:h-[calc(100vh-3.5rem)] max-[60rem]:overflow-y-auto',
          'max-[60rem]:transition-[transform,visibility] max-[60rem]:duration-250 max-[60rem]:ease-(--ease-drawer)',
          menuOpen ? '' : 'max-[60rem]:invisible max-[60rem]:-translate-x-full',
        ]"
      >
        <nav aria-label="Main" class="flex flex-col gap-1">
          <RouterLink
            v-for="item in navItems"
            :key="item.to"
            :to="item.to"
            class="flex h-9 items-center gap-3 rounded-full px-3 text-sm font-medium text-muted transition-colors hover:bg-paper-3 hover:text-ink"
            active-class="bg-paper-3 text-ink"
            @click="menuOpen = false"
          >
            <component :is="item.icon" class="size-4 shrink-0" aria-hidden="true" />
            {{ item.label }}
          </RouterLink>
        </nav>
      </aside>

      <main id="main" tabindex="-1" class="min-w-0 flex-1 p-6 outline-none min-[60rem]:p-8">
        <RouterView />
      </main>
    </div>
  </div>
</template>
