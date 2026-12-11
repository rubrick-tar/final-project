<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Mail, Pencil, Plus, Trash2 } from '@lucide/vue'
import PillButton from '../components/PillButton.vue'
import { dayOf, formatDay, fromInputDay, isOverdue, isPastDay, toInputDay } from '../services/dates'
import { getErrorMessage } from '../services/errors'
import { useEmailsStore } from '../stores/emails'
import { useTasksStore } from '../stores/tasks'
import { useToastStore } from '../stores/toast'
import type { Task, TaskPriority, TaskStatus } from '../types/task'

const store = useTasksStore()
const emails = useEmailsStore()
const toast = useToastStore()
const router = useRouter()

const columns: { status: TaskStatus; label: string }[] = [
  { status: 'todo', label: 'To do' },
  { status: 'in_progress', label: 'In progress' },
  { status: 'done', label: 'Done' },
]
const priorities: TaskPriority[] = ['high', 'medium', 'low']
const priorityFilter = ref<TaskPriority | ''>('')
const dragOver = ref<TaskStatus | null>(null)

const form = reactive({ id: '', title: '', description: '', priority: 'medium' as TaskPriority, due: '' })
const savedDue = ref('')
const saving = ref(false)
const formError = ref('')
const editDialog = ref<HTMLDialogElement | null>(null)
const deleteTarget = ref<Task | null>(null)
const deleteDialog = ref<HTMLDialogElement | null>(null)

const visible = computed(() =>
  store.items.filter((task) => !priorityFilter.value || task.priority === priorityFilter.value),
)

function inColumn(status: TaskStatus) {
  return visible.value.filter((task) => task.status === status)
}

function openForm(task?: Task) {
  form.id = task?.id ?? ''
  form.title = task?.title ?? ''
  form.description = task?.description ?? ''
  form.priority = task?.priority ?? 'medium'
  form.due = task ? toInputDay(dayOf(task)) : ''
  savedDue.value = form.due
  formError.value = ''
  editDialog.value?.showModal()
}

async function save() {
  const title = form.title.trim()
  if (!title) {
    formError.value = 'Title is required.'
    return
  }
  const due = form.due.trim() ? fromInputDay(form.due) : null
  if (form.due.trim() && !due) {
    formError.value = 'Write the due date as DD.MM.YYYY.'
    return
  }
  if (due && form.due.trim() !== savedDue.value && isPastDay(due)) {
    formError.value = "Due date can't be in the past."
    return
  }
  const input = {
    title,
    description: form.description.trim() || null,
    priority: form.priority,
    due_date: due ? `${due}T00:00:00Z` : null,
  }
  saving.value = true
  formError.value = ''
  try {
    if (form.id) await store.update(form.id, input)
    else await store.create(input)
    editDialog.value?.close()
  } catch (e) {
    formError.value = getErrorMessage(e, 'Could not save the task.')
  } finally {
    saving.value = false
  }
}

async function move(id: string, status: TaskStatus) {
  try {
    await store.move(id, status)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not move the task.'), 'error')
  }
}

function onDragStart(event: DragEvent, task: Task) {
  event.dataTransfer?.setData('text/plain', task.id)
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}

function onDragLeave(event: DragEvent) {
  const column = event.currentTarget as HTMLElement
  if (!column.contains(event.relatedTarget as Node | null)) dragOver.value = null
}

function onDrop(event: DragEvent, status: TaskStatus) {
  dragOver.value = null
  const id = event.dataTransfer?.getData('text/plain')
  if (id) move(id, status)
}

function askDelete(task: Task) {
  deleteTarget.value = task
  deleteDialog.value?.showModal()
}

async function confirmDelete() {
  const task = deleteTarget.value
  deleteDialog.value?.close()
  if (!task) return
  try {
    await store.remove(task.id)
  } catch (e) {
    toast.push(getErrorMessage(e, 'Could not delete the task.'), 'error')
  }
}

async function openEmail(emailId: string) {
  emails.select(emailId)
  await router.push('/inbox')
}

const outlineButton =
  'inline-flex h-9 items-center justify-center gap-2 rounded-full px-4 text-sm font-semibold text-ink outline-1 -outline-offset-1 outline-ink press hover:bg-paper-3'
const field = 'w-full rounded-2xl bg-paper px-4 py-2 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2'

onMounted(() => store.load())
</script>

<template>
  <section>
    <div class="flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 class="text-2xl font-semibold tracking-tight text-ink">Tasks</h1>
        <p class="mt-1 text-sm text-ink-2">Drag a task to another column to change its status.</p>
      </div>
      <div class="flex items-center gap-3">
        <label class="sr-only" for="priority-filter">Priority</label>
        <select id="priority-filter" v-model="priorityFilter" class="h-9 rounded-full bg-paper px-4 text-sm text-ink outline-1 -outline-offset-1 outline-rule-2">
          <option value="">All priorities</option>
          <option v-for="p in priorities" :key="p" :value="p">{{ p[0].toUpperCase() + p.slice(1) }}</option>
        </select>
        <PillButton @click="openForm()">
          <Plus class="size-4" aria-hidden="true" />
          New task
        </PillButton>
      </div>
    </div>

    <div v-if="store.loading && !store.items.length" class="mt-4 grid animate-pulse gap-4 min-[60rem]:grid-cols-3" aria-label="Loading tasks">
      <div v-for="n in 3" :key="n" class="space-y-3 rounded-card bg-paper-2 p-4">
        <div class="h-4 w-1/3 rounded-full bg-paper-3" />
        <div class="h-16 rounded-2xl bg-paper-3" />
        <div class="h-16 rounded-2xl bg-paper-3" />
      </div>
    </div>

    <div v-else-if="store.error && !store.items.length" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load tasks</h2>
      <p role="alert" class="mt-1 text-sm text-error">{{ store.error }}</p>
      <PillButton class="mt-4" :loading="store.loading" @click="store.load()">Try again</PillButton>
    </div>

    <div v-else-if="!store.items.length" class="py-12 text-center">
      <h2 class="text-lg font-semibold text-ink">No tasks yet</h2>
      <p class="mt-1 text-sm text-ink-2">Create your first task to get started.</p>
    </div>

    <div v-else class="mt-4 grid gap-4 min-[60rem]:grid-cols-3">
      <div
        v-for="column in columns"
        :key="column.status"
        :aria-label="column.label"
        class="min-h-32 rounded-card bg-paper-2 p-4 transition-colors"
        :class="dragOver === column.status ? 'outline-2 -outline-offset-2 outline-accent' : ''"
        @dragover.prevent="dragOver = column.status"
        @dragleave="onDragLeave"
        @drop.prevent="onDrop($event, column.status)"
      >
        <h2 class="flex items-center justify-between text-sm font-semibold text-ink">
          {{ column.label }}
          <span class="tabular-nums text-muted">{{ inColumn(column.status).length }}</span>
        </h2>
        <ul class="mt-3 space-y-3">
          <li
            v-for="task in inColumn(column.status)"
            :key="task.id"
            draggable="true"
            class="cursor-grab rounded-2xl bg-paper p-3"
            @dragstart="onDragStart($event, task)"
          >
            <div class="flex items-start justify-between gap-2">
              <p class="min-w-0 font-medium text-ink [overflow-wrap:anywhere]">{{ task.title }}</p>
              <span class="shrink-0 rounded-full bg-accent-soft px-2.5 py-0.5 text-xs font-semibold capitalize text-accent-deep">{{ task.priority }}</span>
            </div>
            <p v-if="task.description" class="mt-1 line-clamp-6 whitespace-pre-line text-sm text-ink-2 [overflow-wrap:anywhere]">{{ task.description }}</p>
            <p v-if="dayOf(task)" class="mt-2 text-xs" :class="isOverdue(task) ? 'font-semibold text-error' : 'text-muted'">
              {{ isOverdue(task) ? 'Overdue · ' : 'Due ' }}{{ formatDay(dayOf(task)) }}
            </p>
            <div class="mt-3 flex items-center justify-between gap-2">
              <select
                :value="task.status"
                :aria-label="`Status of ${task.title}`"
                class="h-8 rounded-full bg-paper-2 px-3 text-xs text-ink"
                @change="move(task.id, ($event.target as HTMLSelectElement).value as TaskStatus)"
              >
                <option v-for="c in columns" :key="c.status" :value="c.status">{{ c.label }}</option>
              </select>
              <div class="flex items-center gap-1">
                <button
                  v-if="task.source_email_id"
                  type="button"
                  class="grid size-8 place-items-center rounded-full text-ink-2 hover:bg-paper-3"
                  aria-label="Open source email"
                  @click="openEmail(task.source_email_id)"
                >
                  <Mail class="size-4" aria-hidden="true" />
                </button>
                <button type="button" class="grid size-8 place-items-center rounded-full text-ink-2 hover:bg-paper-3" aria-label="Edit task" @click="openForm(task)">
                  <Pencil class="size-4" aria-hidden="true" />
                </button>
                <button type="button" class="grid size-8 place-items-center rounded-full text-ink-2 hover:bg-paper-3" aria-label="Delete task" @click="askDelete(task)">
                  <Trash2 class="size-4" aria-hidden="true" />
                </button>
              </div>
            </div>
          </li>
        </ul>
        <p v-if="!inColumn(column.status).length" class="mt-3 text-sm text-muted">No tasks here.</p>
      </div>
    </div>

    <dialog ref="editDialog" aria-labelledby="task-form-title" class="m-auto w-full max-w-md rounded-card overscroll-contain bg-paper p-0 text-ink backdrop:bg-ink/40" @click.self="editDialog?.close()">
      <div class="p-6">
        <form class="space-y-3" @submit.prevent="save">
          <h2 id="task-form-title" class="text-lg font-semibold">{{ form.id ? 'Edit task' : 'New task' }}</h2>
          <div>
            <label for="task-title" class="text-sm text-ink-2">Title</label>
            <input id="task-title" v-model="form.title" maxlength="255" autocomplete="off" :class="field" />
          </div>
          <div>
            <label for="task-description" class="text-sm text-ink-2">Description</label>
            <textarea id="task-description" v-model="form.description" rows="6" maxlength="5000" :class="field" />
          </div>
          <div class="grid grid-cols-2 gap-3">
            <div>
              <label for="task-priority" class="text-sm text-ink-2">Priority</label>
              <select id="task-priority" v-model="form.priority" :class="field">
                <option v-for="p in priorities" :key="p" :value="p">{{ p[0].toUpperCase() + p.slice(1) }}</option>
              </select>
            </div>
            <div>
              <label for="task-due" class="text-sm text-ink-2">Due date</label>
              <input id="task-due" v-model="form.due" type="text" inputmode="numeric" autocomplete="off" placeholder="DD.MM.YYYY" :class="field" />
            </div>
          </div>
          <p v-if="formError" role="alert" class="text-sm text-error">{{ formError }}</p>
          <div class="flex justify-end gap-2 pt-2">
            <button type="button" :class="outlineButton" @click="editDialog?.close()">Cancel</button>
            <PillButton type="submit" :loading="saving">Save</PillButton>
          </div>
        </form>
      </div>
    </dialog>

    <dialog ref="deleteDialog" aria-labelledby="delete-title" class="m-auto w-full max-w-md rounded-card overscroll-contain bg-paper p-0 text-ink backdrop:bg-ink/40" @click.self="deleteDialog?.close()">
      <div class="p-6">
        <h2 id="delete-title" class="text-lg font-semibold">Delete this task?</h2>
        <p class="mt-1 text-sm text-ink-2 [overflow-wrap:anywhere]">{{ deleteTarget?.title }}</p>
        <div class="mt-4 flex justify-end gap-2">
          <button type="button" :class="outlineButton" @click="deleteDialog?.close()">Cancel</button>
          <PillButton @click="confirmDelete">Delete</PillButton>
        </div>
      </div>
    </dialog>
  </section>
</template>
