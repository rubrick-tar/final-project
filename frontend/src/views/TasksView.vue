<script setup lang="ts">
import { computed, onMounted, reactive, ref } from 'vue'
import { useRouter } from 'vue-router'
import { Mail, Pencil, Plus, Trash2 } from '@lucide/vue'
import Button from 'primevue/button'
import DatePicker from 'primevue/datepicker'
import Dialog from 'primevue/dialog'
import InputText from 'primevue/inputtext'
import Message from 'primevue/message'
import Select from 'primevue/select'
import Skeleton from 'primevue/skeleton'
import Tag from 'primevue/tag'
import Textarea from 'primevue/textarea'
import { dayOf, formatDay, isOverdue, isPastDay, localDay } from '../services/dates'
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
const priorityOptions = [
  { value: 'high', label: 'High' },
  { value: 'medium', label: 'Medium' },
  { value: 'low', label: 'Low' },
]
const priorityFilterOptions = [{ value: '', label: 'All priorities' }, ...priorityOptions]
const priorityFilter = ref<TaskPriority | ''>('')
const dragOver = ref<TaskStatus | null>(null)

const form = reactive({
  id: '',
  title: '',
  description: '',
  priority: 'medium' as TaskPriority,
  due: null as Date | null,
})
const savedDue = ref('')
const saving = ref(false)
const formError = ref('')
const editVisible = ref(false)
const deleteTarget = ref<Task | null>(null)
const deleteVisible = ref(false)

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
  const day = task ? dayOf(task) : ''
  form.due = day ? new Date(`${day}T00:00:00`) : null
  savedDue.value = day
  formError.value = ''
  editVisible.value = true
}

async function save() {
  const title = form.title.trim()
  if (!title) {
    formError.value = 'Title is required.'
    return
  }
  const due = form.due ? localDay(form.due) : null
  if (due && due !== savedDue.value && isPastDay(due)) {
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
    editVisible.value = false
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
  deleteVisible.value = true
}

async function confirmDelete() {
  const task = deleteTarget.value
  deleteVisible.value = false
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
        <Select
          v-model="priorityFilter"
          :options="priorityFilterOptions"
          option-label="label"
          option-value="value"
          aria-label="Priority"
        />
        <Button label="New task" @click="openForm()">
          <template #icon><Plus class="size-4" aria-hidden="true" /></template>
        </Button>
      </div>
    </div>

    <div v-if="store.loading && !store.items.length" class="mt-4 grid gap-4 min-[60rem]:grid-cols-3" aria-label="Loading tasks">
      <div v-for="n in 3" :key="n" class="space-y-3 rounded-card bg-paper-2 p-4">
        <Skeleton width="33%" height="1rem" />
        <Skeleton height="4rem" borderRadius="16px" />
        <Skeleton height="4rem" borderRadius="16px" />
      </div>
    </div>

    <div v-else-if="store.error && !store.items.length" class="mt-4 rounded-card bg-paper-2 p-6">
      <h2 class="text-base font-semibold text-ink">Could not load tasks</h2>
      <Message severity="error" size="small" variant="simple" class="mt-1">{{ store.error }}</Message>
      <Button class="mt-4" label="Try again" :loading="store.loading" @click="store.load()" />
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
              <Tag :value="task.priority[0].toUpperCase() + task.priority.slice(1)" rounded class="shrink-0" />
            </div>
            <p v-if="task.description" class="mt-1 line-clamp-6 whitespace-pre-line text-sm text-ink-2 [overflow-wrap:anywhere]">{{ task.description }}</p>
            <p v-if="dayOf(task)" class="mt-2 text-xs" :class="isOverdue(task) ? 'font-semibold text-error' : 'text-muted'">
              {{ isOverdue(task) ? 'Overdue · ' : 'Due ' }}{{ formatDay(dayOf(task)) }}
            </p>
            <div class="mt-3 flex items-center justify-between gap-2">
              <Select
                :model-value="task.status"
                :options="columns"
                option-label="label"
                option-value="status"
                size="small"
                :aria-label="`Status of ${task.title}`"
                @update:model-value="move(task.id, $event)"
              />
              <div class="flex items-center gap-1">
                <Button
                  v-if="task.source_email_id"
                  severity="secondary"
                  variant="text"
                  rounded
                  aria-label="Open source email"
                  @click="openEmail(task.source_email_id)"
                >
                  <template #icon><Mail class="size-4" aria-hidden="true" /></template>
                </Button>
                <Button severity="secondary" variant="text" rounded aria-label="Edit task" @click="openForm(task)">
                  <template #icon><Pencil class="size-4" aria-hidden="true" /></template>
                </Button>
                <Button severity="secondary" variant="text" rounded aria-label="Delete task" @click="askDelete(task)">
                  <template #icon><Trash2 class="size-4" aria-hidden="true" /></template>
                </Button>
              </div>
            </div>
          </li>
        </ul>
        <p v-if="!inColumn(column.status).length" class="mt-3 text-sm text-muted">No tasks here.</p>
      </div>
    </div>

    <Dialog v-model:visible="editVisible" modal :header="form.id ? 'Edit task' : 'New task'" :style="{ width: '28rem' }" dismissable-mask>
      <form class="space-y-3" @submit.prevent="save">
        <div class="flex flex-col gap-1">
          <label for="task-title" class="text-sm text-ink-2">Title</label>
          <InputText id="task-title" v-model="form.title" maxlength="255" autocomplete="off" fluid />
        </div>
        <div class="flex flex-col gap-1">
          <label for="task-description" class="text-sm text-ink-2">Description</label>
          <Textarea id="task-description" v-model="form.description" rows="6" maxlength="5000" fluid />
        </div>
        <div class="grid grid-cols-2 gap-3">
          <div class="flex flex-col gap-1">
            <label for="task-priority" class="text-sm text-ink-2">Priority</label>
            <Select
              v-model="form.priority"
              input-id="task-priority"
              :options="priorityOptions"
              option-label="label"
              option-value="value"
              fluid
            />
          </div>
          <div class="flex flex-col gap-1">
            <label for="task-due" class="text-sm text-ink-2">Due date</label>
            <DatePicker v-model="form.due" input-id="task-due" date-format="dd.mm.yy" placeholder="DD.MM.YYYY" show-button-bar fluid />
          </div>
        </div>
        <Message v-if="formError" severity="error" size="small" variant="simple">{{ formError }}</Message>
        <div class="flex justify-end gap-2 pt-2">
          <Button label="Cancel" severity="secondary" variant="outlined" @click="editVisible = false" />
          <Button type="submit" label="Save" :loading="saving" />
        </div>
      </form>
    </Dialog>

    <Dialog v-model:visible="deleteVisible" modal header="Delete this task?" :style="{ width: '28rem' }" dismissable-mask>
      <p class="text-sm text-ink-2 [overflow-wrap:anywhere]">{{ deleteTarget?.title }}</p>
      <div class="mt-4 flex justify-end gap-2">
        <Button label="Cancel" severity="secondary" variant="outlined" @click="deleteVisible = false" />
        <Button label="Delete" @click="confirmDelete" />
      </div>
    </Dialog>
  </section>
</template>
