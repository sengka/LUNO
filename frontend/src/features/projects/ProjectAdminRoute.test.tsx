// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { MemoryRouter, Route, Routes } from 'react-router'
import { api } from '@/lib/api'
import { ProjectAdminRoute } from './ProjectAdminRoute'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

function mount() {
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })}>
      <MemoryRouter initialEntries={['/projeler/7/raporlar']}>
        <Routes>
          <Route element={<ProjectAdminRoute />}>
            <Route path="/projeler/:projectId/raporlar" element={<p>Rapor içeriği</p>} />
          </Route>
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  )
}

it('projenin yöneticisi rapor sayfasını görür (sistem rolü önemli değil)', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ id: 7, my_role: 'YONETICI' })
  mount()
  await screen.findByText('Rapor içeriği')
  expect(get).toHaveBeenCalledWith('/projects/7')
})

it('projede ekip üyesi olan rapor verisini göremez', async () => {
  vi.spyOn(api, 'get').mockResolvedValue({ id: 7, my_role: 'EKIP_UYESI' })
  mount()
  await screen.findByText('Bu işlem için yetkiniz yok')
  expect(screen.queryByText('Rapor içeriği')).toBeNull()
})

it('üyesi olmadığı projede (403) rapor verisini göremez', async () => {
  vi.spyOn(api, 'get').mockRejectedValue(new Error('403'))
  mount()
  await screen.findByText('Bu işlem için yetkiniz yok')
  expect(screen.queryByText('Rapor içeriği')).toBeNull()
})
