// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { ApiError } from '@/lib/api'
import { tasksApi, taskKeys } from './api'
import { TaskDependencies } from './TaskDependencies'
import type { Task } from './types'
// #388: bağımlılık yönetimi projedeki role bağlı
vi.mock('@/features/projects/useIsProjectAdmin', () => ({ useIsProjectAdmin: vi.fn() }))
afterEach(() => { cleanup(); vi.restoreAllMocks() })
const original = { id: 2, project_id: 1, title: 'Bekleyen görev', depends_on: [1], subtask_count: 0 } as Task
function setup(admin = true) {
  vi.mocked(useIsProjectAdmin).mockReturnValue(admin)
  let stored = { ...original }
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  client.setQueryDefaults(['tasks', 'gantt', 1], { gcTime: Infinity })
  client.setQueryData(['tasks', 'gantt', 1], { items: [] })
  vi.spyOn(tasksApi, 'getDetail').mockImplementation(async id => id === 2 ? stored : ({ ...original, id, title: id === 1 ? 'Öncül görev' : 'Diğer görev', depends_on: [] }))
  const candidates = vi.spyOn(tasksApi, 'dependencyCandidates').mockResolvedValue({ items: [stored, { ...original, id: 1, title: 'Öncül görev' }, { ...original, id: 3, title: 'Diğer görev' }], page: 1, limit: 10, total: 3 })
  const add = vi.spyOn(tasksApi, 'addDependency').mockImplementation(async (_taskId, id) => { stored = { ...stored, depends_on: [...stored.depends_on, id] }; return stored })
  const remove = vi.spyOn(tasksApi, 'removeDependency').mockImplementation(async (_taskId, id) => { stored = { ...stored, depends_on: stored.depends_on.filter(value => value !== id) } })
  function Detail() {
    const query = useQuery({ queryKey: taskKeys.detail(2), queryFn: () => tasksApi.getDetail(2), initialData: original })
    return <TaskDependencies task={query.data} />
  }
  render(<QueryClientProvider client={client}><MemoryRouter><Detail /></MemoryRouter></QueryClientProvider>)
  return { client, candidates, add, remove }
}
it('kendini ve mevcut bağımlılığı seçtirmez; ekleme/kaldırma detay ve Gantt önbelleğini günceller', async () => {
  const { client, add, remove } = setup()
  await screen.findByRole('radio', { name: /#3/ })
  expect(screen.getByRole('radio', { name: /#2/ }).hasAttribute('disabled')).toBe(true)
  expect(screen.getByRole('radio', { name: /#1/ }).hasAttribute('disabled')).toBe(true)
  fireEvent.click(screen.getByRole('radio', { name: /#3/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Bağımlılık ekle' }))
  await screen.findByRole('link', { name: /#3/ })
  expect(add).toHaveBeenCalledExactlyOnceWith(2, 3)
  expect(client.getQueryData<Task>(taskKeys.detail(2))?.depends_on).toEqual([1,3])
  expect(client.getQueryState(['tasks', 'gantt', 1])?.isInvalidated).toBe(true)
  await waitFor(() => expect(screen.getByRole('button', { name: '#3 bağımlılığını kaldır' }).hasAttribute('disabled')).toBe(false))
  fireEvent.click(screen.getByRole('button', { name: '#3 bağımlılığını kaldır' }))
  await waitFor(() => expect(screen.queryByRole('link', { name: /#3/ })).toBeNull())
  expect(remove).toHaveBeenCalledExactlyOnceWith(2,3)
  expect(client.getQueryData<Task>(taskKeys.detail(2))?.depends_on).toEqual([1])
})
it('döngü hatasını anlaşılır gösterir; başarısız ekleme listeyi değiştirmez', async () => {
  const { add, client } = setup()
  add.mockRejectedValue(new ApiError(400, { code: 'CIRCULAR_DEPENDENCY', message: 'Döngü', fields: null, details: null }))
  fireEvent.click(await screen.findByRole('radio', { name: /#3/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Bağımlılık ekle' }))
  await screen.findByText(/Bu bağımlılık döngü oluşturur/)
  expect(client.getQueryData<Task>(taskKeys.detail(2))?.depends_on).toEqual([1])
})
it('ekip üyesi yalnız görüntüler; aday veya mutasyon isteği yapmaz', async () => {
  const { candidates, add, remove } = setup(false)
  expect((await screen.findByRole('link', { name: /Öncül görev/ })).getAttribute('href')).toBe('/gorevler/1')
  expect(screen.queryByRole('button', { name: 'Bağımlılık ekle' })).toBeNull()
  expect(screen.queryByText('Kaldır')).toBeNull()
  expect(candidates).not.toHaveBeenCalled()
  expect(add).not.toHaveBeenCalled()
  expect(remove).not.toHaveBeenCalled()
})
it.each([
  [400, 'DIFFERENT_PROJECT', 'yalnızca aynı projedeki'],
  [403, 'FORBIDDEN', 'yönetici ve bu projenin üyesi'],
  [404, 'TASK_NOT_FOUND', 'Görev veya bağımlılık görevi bulunamadı'],
] as const)('API %s %s hatasını açıklayıp mevcut ilişkileri korur', async (status, code, message) => {
  const { add, client } = setup()
  add.mockRejectedValue(new ApiError(status, { code, message: 'API hatası', fields: null, details: null }))
  fireEvent.click(await screen.findByRole('radio', { name: /#3/ }))
  fireEvent.click(screen.getByRole('button', { name: 'Bağımlılık ekle' }))
  await screen.findByText(new RegExp(message))
  expect(client.getQueryData<Task>(taskKeys.detail(2))?.depends_on).toEqual([1])
})
