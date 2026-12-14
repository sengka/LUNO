// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, render, screen, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { useAuth } from '@/features/auth/auth-context'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { filesApi } from './api'
import { ProjectFiles } from './ProjectFiles'
import type { ProjectFile } from './types'

vi.mock('@/features/auth/auth-context', () => ({ useAuth: vi.fn() }))
vi.mock('@/features/projects/useIsProjectAdmin', () => ({ useIsProjectAdmin: vi.fn() }))
afterEach(() => { cleanup(); vi.restoreAllMocks() })

const file = (id: number, name: string, taskId: number | null): ProjectFile => ({
  id, name, size_bytes: 2048, mime_type: 'application/octet-stream', project_id: 7, task_id: taskId,
  uploaded_by: { id: 1, full_name: 'Aybüke Turgun', avatar_url: null }, comment_count: 0, created_at: '2026-12-14T09:00:00Z',
})

it('görevsiz belgeleri ve görev dosyalarını ayrı listeler; yükleme alanı gösterir', async () => {
  vi.mocked(useAuth).mockReturnValue({ user: { id: 1 }, isAdmin: false } as ReturnType<typeof useAuth>)
  vi.mocked(useIsProjectAdmin).mockReturnValue(true)
  const list = vi.spyOn(filesApi, 'listForProject').mockResolvedValue({
    items: [file(1, 'Sprint 9 raporu.docx', null), file(2, 'ekran.png', 12)], total: 2, page: 1, limit: 100,
  })
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
      <ProjectFiles projectId={7} />
    </QueryClientProvider>,
  )
  await screen.findByText('Sprint 9 raporu.docx')
  const docs = screen.getByRole('region', { name: /Proje belgeleri/ })
  expect(within(docs).getByText('Sprint 9 raporu.docx')).toBeTruthy()
  expect(within(docs).queryByText('ekran.png')).toBeNull()
  const taskFiles = screen.getByRole('region', { name: /Görev dosyaları/ })
  expect(within(taskFiles).getByText('ekran.png')).toBeTruthy()
  expect(list).toHaveBeenCalledWith(7)
  expect(within(docs).getByText('Dosyayı buraya sürükle veya seç')).toBeTruthy()
})
