import { beforeEach, describe, expect, it, vi } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { api } from '../services/api'
import { useTasksStore } from './tasks'
import type { Task } from '../types/task'

vi.mock('../services/api', () => ({
  api: { get: vi.fn(), post: vi.fn(), patch: vi.fn(), delete: vi.fn() },
  setAuthFailureHandler: vi.fn(),
}))

const get = vi.mocked(api.get)
const post = vi.mocked(api.post)
const patch = vi.mocked(api.patch)
const del = vi.mocked(api.delete)

function task(id: string, overrides: Partial<Task> = {}): Task {
  return {
    id,
    source_email_id: null,
    title: `Task ${id}`,
    description: null,
    priority: 'medium',
    status: 'todo',
    due_date: null,
    created_at: '2026-01-01T10:00:00Z',
    updated_at: '2026-01-01T10:00:00Z',
    ...overrides,
  }
}

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
})

describe('tasks store', () => {
  it('loads tasks', async () => {
    get.mockResolvedValue({ data: [task('1'), task('2')] })
    const store = useTasksStore()
    await store.load()
    expect(get).toHaveBeenCalledWith('/tasks', { params: { limit: 200 } })
    expect(store.items).toHaveLength(2)
    expect(store.loading).toBe(false)
  })

  it('keeps an error message when loading fails', async () => {
    get.mockRejectedValue(new Error('boom'))
    const store = useTasksStore()
    await store.load()
    expect(store.error).toBe('Could not load tasks.')
    expect(store.loading).toBe(false)
  })

  it('adds a created task first', async () => {
    get.mockResolvedValue({ data: [task('1')] })
    post.mockResolvedValue({ data: task('2') })
    const store = useTasksStore()
    await store.load()
    await store.create({ title: 'Task 2', description: null, priority: 'medium', due_date: null })
    expect(store.items.map((item) => item.id)).toEqual(['2', '1'])
  })

  it('replaces an updated task', async () => {
    get.mockResolvedValue({ data: [task('1')] })
    patch.mockResolvedValue({ data: task('1', { title: 'New' }) })
    const store = useTasksStore()
    await store.load()
    await store.update('1', { title: 'New' })
    expect(patch).toHaveBeenCalledWith('/tasks/1', { title: 'New' })
    expect(store.items[0].title).toBe('New')
  })

  it('moves a task optimistically', async () => {
    get.mockResolvedValue({ data: [task('1')] })
    let finish: (value: unknown) => void = () => {}
    patch.mockReturnValue(new Promise((resolve) => (finish = resolve)))
    const store = useTasksStore()
    await store.load()
    const pending = store.move('1', 'done')
    expect(store.items[0].status).toBe('done')
    finish({ data: task('1', { status: 'done' }) })
    await pending
    expect(patch).toHaveBeenCalledWith('/tasks/1', { status: 'done' })
  })

  it('rolls a move back when the request fails', async () => {
    get.mockResolvedValue({ data: [task('1')] })
    patch.mockRejectedValue(new Error('boom'))
    const store = useTasksStore()
    await store.load()
    await expect(store.move('1', 'done')).rejects.toThrow('boom')
    expect(store.items[0].status).toBe('todo')
  })

  it('does not call the API when the status is unchanged', async () => {
    get.mockResolvedValue({ data: [task('1')] })
    const store = useTasksStore()
    await store.load()
    await store.move('1', 'todo')
    expect(patch).not.toHaveBeenCalled()
  })

  it('removes a task', async () => {
    get.mockResolvedValue({ data: [task('1'), task('2')] })
    del.mockResolvedValue({})
    const store = useTasksStore()
    await store.load()
    await store.remove('1')
    expect(del).toHaveBeenCalledWith('/tasks/1')
    expect(store.items.map((item) => item.id)).toEqual(['2'])
  })
})
