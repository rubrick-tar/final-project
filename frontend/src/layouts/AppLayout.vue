<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { RouterLink, RouterView } from 'vue-router'
import Button from 'primevue/button'
import {
  BriefcaseBusiness,
  ChartColumn,
  ChevronLeft,
  ChevronRight,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  Settings,
  Sparkles,
  X,
} from '@lucide/vue'
import { useAuthStore } from '../stores/auth'

const mainItems = [
  { to: '/dashboard', label: 'Dashboard', glyph: LayoutDashboard },
  { to: '/cases', label: 'Cases', glyph: BriefcaseBusiness },
  { to: '/inbox', label: 'Inbox', glyph: Inbox },
  { to: '/assistant', label: 'Assistant', glyph: Sparkles },
  { to: '/analytics', label: 'Analytics', glyph: ChartColumn },
]
const accountItems = [{ to: '/settings', label: 'Settings', glyph: Settings }]

const collapsed = ref(localStorage.getItem('sidebar-collapsed') === '1')
function toggleCollapsed() {
  collapsed.value = !collapsed.value
  localStorage.setItem('sidebar-collapsed', collapsed.value ? '1' : '0')
}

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
      <RouterLink to="/dashboard" class="text-xl font-extrabold tracking-tight text-ink"><span>Warranty<span class="text-accent">Desk</span></span></RouterLink>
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
          'shrink-0 p-3 transition-[width] duration-200',
          collapsed ? 'min-[60rem]:w-[5.5rem]' : 'min-[60rem]:w-64',
          'w-64 min-[60rem]:sticky min-[60rem]:top-14 min-[60rem]:h-[calc(100vh-3.5rem)]',
          'max-[60rem]:fixed max-[60rem]:inset-y-14 max-[60rem]:left-0 max-[60rem]:z-20 max-[60rem]:h-[calc(100vh-3.5rem)]',
          'max-[60rem]:transition-[transform,visibility] max-[60rem]:duration-250 max-[60rem]:ease-(--ease-drawer)',
          menuOpen ? '' : 'max-[60rem]:invisible max-[60rem]:-translate-x-full',
        ]"
      >
        <nav
          aria-label="Main"
          class="flex h-full flex-col overflow-y-auto rounded-3xl bg-paper-2 p-3 shadow-[0_1px_3px_oklch(35%_0.1_290/0.2)] ring-1 ring-rule"
        >
          <button
            type="button"
            class="ml-auto hidden size-7 cursor-pointer place-items-center rounded-full bg-paper text-muted ring-1 ring-rule transition-colors hover:text-ink min-[60rem]:grid"
            :aria-label="collapsed ? 'Expand sidebar' : 'Collapse sidebar'"
            :aria-expanded="!collapsed"
            @click="toggleCollapsed"
          >
            <ChevronRight v-if="collapsed" class="size-4" aria-hidden="true" />
            <ChevronLeft v-else class="size-4" aria-hidden="true" />
          </button>

          <template v-for="(group, index) in [{ title: 'Menu', items: mainItems }, { title: 'Account', items: accountItems }]" :key="group.title">
            <p
              :class="['px-3 text-xs font-medium text-muted', index ? 'mt-5' : 'mt-2', collapsed ? 'min-[60rem]:invisible min-[60rem]:h-0 min-[60rem]:overflow-hidden' : '']"
            >
              {{ group.title }}
            </p>
            <RouterLink
              v-for="item in group.items"
              :key="item.to"
              :to="item.to"
              :title="item.label"
              :class="['mt-1 flex h-10 items-center gap-3 rounded-full px-3 text-sm font-semibold text-ink-2 transition-colors hover:bg-paper-3 hover:text-ink', collapsed ? 'min-[60rem]:justify-center' : '']"
              active-class="!bg-accent !text-accent-ink"
              @click="menuOpen = false"
            >
              <component :is="item.glyph" class="size-5 shrink-0" aria-hidden="true" />
              <span :class="collapsed ? 'min-[60rem]:sr-only' : ''">{{ item.label }}</span>
            </RouterLink>
          </template>

          <button
            type="button"
            title="Log out"
            :class="['mt-auto flex h-10 cursor-pointer items-center gap-3 rounded-full px-3 text-sm font-semibold text-ink-2 transition-colors hover:bg-paper-3 hover:text-ink', collapsed ? 'min-[60rem]:justify-center' : '']"
            @click="signOut"
          >
            <LogOut class="size-5 shrink-0" aria-hidden="true" />
            <span :class="collapsed ? 'min-[60rem]:sr-only' : ''">Log out</span>
          </button>
        </nav>
      </aside>
      <main id="main" tabindex="-1" class="min-w-0 flex-1 p-6 outline-none min-[60rem]:p-8">
        <RouterView />
      </main>
    </div>
  </div>
</template>
