// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter } from 'react-router'
import { api } from '@/lib/api'
import { WorkloadSummary } from './WorkloadSummary'

afterEach(() => { cleanup(); vi.restoreAllMocks() })
function mount() {
  return render(<QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
    <MemoryRouter><WorkloadSummary projectId={7} /></MemoryRouter>
  </QueryClientProvider>)
}

it('API eforunu ve aşım kararını kullanır; null kapasiteyi sıfırdan ayırır', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ members: [
    { user: { id: 1, full_name: 'Tanımsız' }, open_points: 13, capacity_points: null, is_over_capacity: false },
    { user: { id: 2, full_name: 'Sıfır' }, open_points: 0, capacity_points: 0, is_over_capacity: false },
    { user: { id: 3, full_name: 'Aşım' }, open_points: 8, capacity_points: 5, is_over_capacity: true },
    { user: { id: 4, full_name: 'Eşit' }, open_points: 5, capacity_points: 5, is_over_capacity: false },
  ] })
  mount()
  await screen.findByText('Tanımsız')
  expect(get).toHaveBeenCalledWith('/projects/7/workload')
  const rows = screen.getAllByRole('listitem')
  expect(rows[0].textContent).toContain('13 açık efor · Kapasite tanımsız')
  expect(rows[1].textContent).toContain('0 açık efor · 0 puan')
  expect(within(rows[2]).getByText('Kapasite aşıldı')).toBeTruthy()
  expect(within(rows[3]).queryByText('Kapasite aşıldı')).toBeNull()
  expect(screen.getAllByText('Kapasite aşıldı')).toHaveLength(1)
})

it('yüklenme ve boş yanıtı ayrı gösterir', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ members: [] })
  mount()
  expect(screen.getByRole('status').textContent).toContain('yükleniyor')
  await screen.findByText('İş yükü gösterilecek üye yok.')
})

it('API hatasını boş veri gibi göstermez ve tekrar dener', async () => {
  const get = vi.spyOn(api, 'get').mockRejectedValueOnce(new Error('offline')).mockResolvedValue({ members: [] })
  mount()
  await screen.findByRole('alert')
  expect(screen.queryByText('İş yükü gösterilecek üye yok.')).toBeNull()
  fireEvent.click(screen.getByRole('button', { name: 'Tekrar dene' }))
  await screen.findByText('İş yükü gösterilecek üye yok.')
  expect(get).toHaveBeenCalledTimes(2)
})
