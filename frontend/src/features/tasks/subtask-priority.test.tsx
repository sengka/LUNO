// @vitest-environment jsdom
// Alt görev önceliği ekranı (US-046, FR-039; sözleşme 6.10 ve 6.1, #356)
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { api } from '@/lib/api'
import { TaskSubtasks } from './TaskSubtasks'
import type { Task } from './types'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const parent = { id: 1, project_id: 3, parent_id: null, title: 'Ana görev', subtask_count: 0, subtask_done_count: 0 } as unknown as Task

function subtask(id: number, title: string, priority: string | null, status = 'TODO') {
  return { id, project_id: 3, parent_id: 1, title, status, priority } as unknown as Task
}

function mount(task: Task = parent) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter><TaskSubtasks task={task} /></MemoryRouter>
    </QueryClientProvider>,
  )
}

function emptyList() {
  return vi.spyOn(api, 'get').mockResolvedValue({ items: [], total: 0, page: 1, limit: 10 })
}

it('öncelik seçimi üç değeri ve "Belirtilmedi" seçeneğini sunar', async () => {
  emptyList()
  mount()
  const select = await screen.findByLabelText<HTMLSelectElement>('Öncelik')
  expect([...select.options].map((option) => option.value)).toEqual(['', 'DUSUK', 'ORTA', 'YUKSEK'])
  expect([...select.options].map((option) => option.textContent)).toEqual(['Belirtilmedi', 'Düşük', 'Orta', 'Yüksek'])
  expect(select.value).toBe('')
})

it('seçilen öncelik alt görev isteğinde gönderilir', async () => {
  emptyList()
  const post = vi.spyOn(api, 'post').mockResolvedValue(subtask(5, 'Yeni alt görev', 'YUKSEK'))
  mount()

  fireEvent.change(await screen.findByLabelText('Yeni alt görev'), { target: { value: 'Yeni alt görev' } })
  fireEvent.change(screen.getByLabelText('Öncelik'), { target: { value: 'YUKSEK' } })
  fireEvent.click(screen.getByRole('button', { name: 'Alt görev ekle' }))

  await waitFor(() => expect(post).toHaveBeenCalledWith('/tasks/1/subtasks', { title: 'Yeni alt görev', priority: 'YUKSEK' }))
})

it('öncelik seçilmezse alan isteğe eklenmez', async () => {
  emptyList()
  const post = vi.spyOn(api, 'post').mockResolvedValue(subtask(6, 'Önceliksiz', null))
  mount()

  fireEvent.change(await screen.findByLabelText('Yeni alt görev'), { target: { value: 'Önceliksiz' } })
  fireEvent.click(screen.getByRole('button', { name: 'Alt görev ekle' }))

  await waitFor(() => expect(post).toHaveBeenCalledWith('/tasks/1/subtasks', { title: 'Önceliksiz' }))
})

it('alt görev listesi öncelik etiketini API sırasıyla gösterir', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({
    items: [subtask(7, 'Acil iş', 'YUKSEK'), subtask(8, 'Orta iş', 'ORTA'), subtask(9, 'Önceliksiz iş', null)],
    total: 3, page: 1, limit: 10,
  })
  mount({ ...parent, subtask_count: 3 } as unknown as Task)

  await screen.findByText('Acil iş')
  // Satır metinleri: başlık + (varsa) öncelik rozeti + durum. Öncelik seçeneği listesiyle
  // karışmasın diye liste satırları üzerinden bakılıyor.
  const rows = screen.getAllByRole('listitem').map((row) => row.textContent)
  expect(rows[0]).toContain('Yüksek')
  expect(rows[1]).toContain('Orta')
  // Önceliği olmayan alt görevde rozet çizilmez: yalnızca durum etiketi kalır.
  expect(rows[2]).toBe('Önceliksiz işYapılacak')
  expect(screen.getAllByRole('link').map((link) => link.textContent)).toEqual(['Acil iş', 'Orta iş', 'Önceliksiz iş'])
})

it('başarılı eklemeden sonra öncelik seçimi sıfırlanır', async () => {
  emptyList()
  vi.spyOn(api, 'post').mockResolvedValue(subtask(10, 'Eklenen', 'DUSUK'))
  mount()

  fireEvent.change(await screen.findByLabelText('Yeni alt görev'), { target: { value: 'Eklenen' } })
  fireEvent.change(screen.getByLabelText('Öncelik'), { target: { value: 'DUSUK' } })
  fireEvent.click(screen.getByRole('button', { name: 'Alt görev ekle' }))

  await waitFor(() => expect(screen.getByLabelText<HTMLSelectElement>('Öncelik').value).toBe(''))
})
