import { ref } from 'vue'
import { defineStore } from 'pinia'
import { api } from '../services/api'
import { getErrorMessage } from '../services/errors'
import type { Task, TaskInput, TaskStatus } from '../types/task'

export const useTasksStore = defineStore('tasks', () => {
  const items = ref<Task[]>([])
  const loading = ref(false)
  const error = ref('')

  async function load() {
    loading.value = true
    error.value = ''
    try {
      const { data } = await api.get<Task[]>('/tasks', { params: { limit: 200 } })
      items.value = data
    } catch (e) {
      error.value = getErrorMessage(e, 'Could not load tasks.')
    } finally {
      loading.value = false
    }
  }

  function replace(task: Task) {
    items.value = items.value.map((item) => (item.id === task.id ? task : item))
  }

  async function create(input: TaskInput & { source_email_id?: string }) {
    const { data } = await api.post<Task>('/tasks', input)
    items.value = [data, ...items.value]
    return data
  }

  async function update(id: string, input: Partial<TaskInput>) {
    const { data } = await api.patch<Task>(`/tasks/${id}`, input)
    replace(data)
    return data
  }

  async function move(id: string, status: TaskStatus) {
    const previous = items.value.find((item) => item.id === id)
    if (!previous || previous.status === status) return
    replace({ ...previous, status })
    try {
      const { data } = await api.patch<Task>(`/tasks/${id}`, { status })
      replace(data)
    } catch (e) {
      replace(previous)
      throw e
    }
  }

  async function remove(id: string) {
    await api.delete(`/tasks/${id}`)
    items.value = items.value.filter((item) => item.id !== id)
  }

  return { items, loading, error, load, create, update, move, remove }
})
