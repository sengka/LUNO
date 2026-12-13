// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { api } from '@/lib/api'
import { TaskSearch } from './TaskSearch'
vi.mock('./KanbanBoard', () => ({ KanbanBoard: () => <p>Asıl Kanban panosu</p> }))
vi.mock('./TaskCard', () => ({ TaskCard: ({ task }: { task: { id: number; title: string } }) => <a href={`/gorevler/${task.id}`}>{task.title}</a> }))
afterEach(() => { cleanup(); vi.restoreAllMocks() })
function setup(search: (path: string) => unknown, entry = '/') {
  const get = vi.spyOn(api, 'get').mockImplementation(async path => {
    if (path.endsWith('/members')) return [{ user: { id: 2, full_name: 'Ayşe' } }]
    if (path.endsWith('/labels')) return [{ id: 3, name: 'Arayüz' }]
    if (path.endsWith('/sprints')) return [{ id: 4, name: 'Sprint 9' }]
    return search(path)
  })
  render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}><MemoryRouter initialEntries={[entry]}><TaskSearch projectId={1} /></MemoryRouter></QueryClientProvider>)
  return get
}
it('filtreleri sunucuya birlikte gönderir, sayfalamayı sıfırlar ve temizleyince Kanban geri gelir', async () => {
  const get = setup(path => ({ items: [{ id: 20, title: path.includes('page=2') ? 'İkinci sayfa' : 'Bulunan görev' }], total: 25, page: 1, limit: 12 }))
  await screen.findByRole('option', { name: 'Ayşe' })
  fireEvent.change(screen.getByLabelText('Kişi'), { target: { value: '2' } })
  await screen.findByText('Bulunan görev')
  fireEvent.click(screen.getByRole('button', { name: 'Sonraki' }))
  await screen.findByText('İkinci sayfa')
  fireEvent.change(screen.getByLabelText('Durum'), { target: { value: 'TODO' } })
  fireEvent.change(screen.getByLabelText('Öncelik'), { target: { value: 'YUKSEK' } })
  fireEvent.change(screen.getByLabelText('Etiket'), { target: { value: '3' } })
  fireEvent.change(screen.getByLabelText('Sprint'), { target: { value: '4' } })
  await waitFor(() => expect(get.mock.calls.some(([path]) => path.includes('page=1&limit=12&assignee_id=2&status=TODO&priority=YUKSEK&label_id=3&sprint_id=4'))).toBe(true))
  expect((await screen.findByText('Bulunan görev')).getAttribute('href')).toBe('/gorevler/20')
  fireEvent.click(screen.getByRole('button', { name: 'Filtreleri temizle' }))
  expect(screen.getByText('Asıl Kanban panosu')).toBeTruthy()
})
it('aramayı geciktirir; eski yanıt yeni aramayı ezmez', async () => {
  let finishOld!: (value: unknown) => void
  const get = setup(path => path.includes('search=eski') ? new Promise(resolve => { finishOld = resolve }) : { items: [{ id: 9, title: 'Yeni sonuç' }], total: 1, page: 1, limit: 12 })
  fireEvent.change(screen.getByLabelText('Görev adı'), { target: { value: 'e' } })
  fireEvent.change(screen.getByLabelText('Görev adı'), { target: { value: 'eski' } })
  expect(get.mock.calls.some(([path]) => path.includes('search='))).toBe(false)
  await waitFor(() => expect(finishOld).toBeTypeOf('function'))
  fireEvent.change(screen.getByLabelText('Görev adı'), { target: { value: 'yeni' } })
  await screen.findByText('Yeni sonuç')
  finishOld({ items: [{ id: 8, title: 'Eski sonuç' }], total: 1, page: 1, limit: 12 })
  await waitFor(() => expect(screen.queryByText('Eski sonuç')).toBeNull())
  expect(screen.getByText('Yeni sonuç')).toBeTruthy()
})
it('hata boş başarı değildir; tekrar deneme gerçek boş sonuca döner', async () => {
  let fail = true
  setup(() => { if (fail) throw new Error('offline'); return { items: [], total: 0, page: 1, limit: 12 } })
  fireEvent.change(screen.getByLabelText('Durum'), { target: { value: 'DONE' } })
  await screen.findByRole('alert')
  expect(screen.queryByText(/Eşleşen görev yok/)).toBeNull()
  fail = false
  fireEvent.click(screen.getByRole('button', { name: 'Tekrar dene' }))
  await screen.findByText(/Eşleşen görev yok/)
})

it('detaydan geri dönüş için URL üzerindeki filtre ve sayfayı korur', async () => {
  const get = setup(() => ({ items: [], total: 25, page: 2, limit: 12 }), '/?search=Arama&status=TODO&page=2')
  await screen.findByText(/Eşleşen görev yok/)
  expect((screen.getByLabelText('Görev adı') as HTMLInputElement).value).toBe('Arama')
  expect((screen.getByLabelText('Durum') as HTMLSelectElement).value).toBe('TODO')
  expect(get.mock.calls.some(([path]) => path.includes('page=2&limit=12&search=Arama&status=TODO'))).toBe(true)
})
