// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { sprintsApi } from './api'
import { SprintPlanning } from './SprintPlanning'

vi.mock('@/features/projects/useIsProjectAdmin', () => ({ useIsProjectAdmin: vi.fn() }))
afterEach(() => { cleanup(); vi.restoreAllMocks() })

function mount(isProjectAdmin: boolean) {
  vi.mocked(useIsProjectAdmin).mockReturnValue(isProjectAdmin)
  vi.spyOn(sprintsApi, 'list').mockResolvedValue([{
    id: 5, project_id: 7, name: 'Sprint 5', goal: null, start_date: '2026-12-01', end_date: '2026-12-14',
    capacity_points: null, total_points: 0, done_points: 0, progress_percent: 0, is_active: true,
  }])
  vi.spyOn(sprintsApi, 'tasksOf').mockResolvedValue({ items: [], total: 0, page: 1, limit: 100 })
  vi.spyOn(sprintsApi, 'openTasks').mockResolvedValue({ items: [], total: 0, page: 1, limit: 100 })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <SprintPlanning projectId={7} />
    </QueryClientProvider>,
  )
}

it('"Sprint raporu oluştur" düğmesi proje yöneticisine görünür', async () => {
  mount(true)
  expect(await screen.findByRole('button', { name: 'Sprint raporu oluştur' })).toBeTruthy()
})

it('"Sprint raporu oluştur" düğmesi ekip üyesine görünmez', async () => {
  mount(false)
  await screen.findByRole('region', { name: 'Sprint 5 özeti' })
  expect(screen.queryByRole('button', { name: 'Sprint raporu oluştur' })).toBeNull()
})
