<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import Button from 'primevue/button'
import Menu from 'primevue/menu'
import {
  BriefcaseBusiness,
  CalendarClock,
  ChartColumn,
  Inbox,
  LayoutDashboard,
  ListChecks,
  LogOut,
  Menu as MenuIcon,
  Settings,
  Sparkles,
  X,
} from '@lucide/vue'
import { useAuthStore } from '../stores/auth'

const navItems = [
  { to: '/dashboard', label: 'Dashboard', glyph: LayoutDashboard },
  { to: '/cases', label: 'Cases', glyph: BriefcaseBusiness },
  { to: '/inbox', label: 'Inbox', glyph: Inbox },
  { to: '/assistant', label: 'Assistant', glyph: Sparkles },
  { to: '/tasks', label: 'Tasks', glyph: ListChecks },
  { to: '/follow-ups', label: 'Follow-ups', glyph: CalendarClock },
  { to: '/analytics', label: 'Analytics', glyph: ChartColumn },
  { to: '/settings', label: 'Settings', glyph: Settings },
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
      <Button
        class="min-[60rem]:hidden"
        severity="secondary"
        variant="text"
        rounded
        aria-label="Toggle navigation"
        :aria-expanded="menuOpen"
        aria-controls="app-sidebar"
        @click="menuOpen = !menuOpen"
      >
        <template #icon>
          <X v-if="menuOpen" class="size-5" aria-hidden="true" />
          <MenuIcon v-else class="size-5" aria-hidden="true" />
        </template>
      </Button>
      <RouterLink to="/dashboard" class="text-base font-semibold tracking-tight text-ink">WarrantyDesk</RouterLink>
      <Button class="ml-auto" label="Sign out" severity="secondary" variant="text" @click="signOut">
        <template #icon><LogOut class="size-4" aria-hidden="true" /></template>
      </Button>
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
        <Menu :model="navItems" aria-label="Main" class="w-full border-0 bg-transparent p-0">
          <template #item="{ item }">
            <RouterLink
              :to="item.to"
              class="flex h-9 items-center gap-3 rounded-full px-3 text-sm font-medium text-muted transition-colors hover:bg-paper-3 hover:text-ink"
              active-class="bg-paper-3 text-ink"
              @click="menuOpen = false"
            >
              <component :is="item.glyph" class="size-4 shrink-0" aria-hidden="true" />
              {{ item.label }}
            </RouterLink>
          </template>
        </Menu>
      </aside>

      <main id="main" tabindex="-1" class="min-w-0 flex-1 p-6 outline-none min-[60rem]:p-8">
        <RouterView />
      </main>
    </div>
  </div>
</template>
