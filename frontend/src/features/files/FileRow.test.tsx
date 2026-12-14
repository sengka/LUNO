// @vitest-environment jsdom
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, expect, it, vi } from 'vitest'
import { useAuth } from '@/features/auth/auth-context'
import { useIsProjectAdmin } from '@/features/projects/useIsProjectAdmin'
import { FileRow } from './FileRow'
import { filesApi } from './api'
import type { ProjectFile } from './types'

vi.mock('@/features/auth/auth-context', () => ({ useAuth: vi.fn() }))
// #388: silme yetkisi projedeki role bağlı
vi.mock('@/features/projects/useIsProjectAdmin', () => ({ useIsProjectAdmin: vi.fn() }))

const file: ProjectFile = {
  id: 27, name: 'rapor.pdf', size_bytes: 512, mime_type: 'application/pdf',
  project_id: 3, task_id: 4, uploaded_by: { id: 5, full_name: 'Ekip Üyesi', avatar_url: null },
  comment_count: 0, created_at: '2026-11-30T09:00:00Z',
}

function mount(userId: number, isProjectAdmin = false) {
  vi.mocked(useAuth).mockReturnValue({ user: { id: userId }, isAdmin: false } as ReturnType<typeof useAuth>)
  vi.mocked(useIsProjectAdmin).mockReturnValue(isProjectAdmin)
  const onDeleted = vi.fn()
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { mutations: { retry: false } } })}>
      <ul><FileRow file={file} onDeleted={onDeleted} /></ul>
    </QueryClientProvider>,
  )
  return onDeleted
}

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

it('US-019: ekip üyesi seçtiği dosyanın indirmesini başlatır', async () => {
  const download = vi.spyOn(filesApi, 'download').mockResolvedValue(new Headers())
  mount(10)
  fireEvent.click(screen.getByRole('button', { name: 'rapor.pdf dosyasını indir' }))
  await waitFor(() => expect(download).toHaveBeenCalledExactlyOnceWith(file))
})

it.each([[5, false], [10, true]])('US-035: silme onayı gerekir (kullanıcı %i, proje yöneticisi %s)', async (userId, isProjectAdmin) => {
  const remove = vi.spyOn(filesApi, 'remove').mockResolvedValue(undefined)
  const onDeleted = mount(userId, isProjectAdmin)
  const deleteButton = screen.getByRole('button', { name: 'rapor.pdf dosyasını sil' })

  fireEvent.click(deleteButton)
  await screen.findByText('Dosyayı silmek istediğine emin misin?')
  fireEvent.click(screen.getByRole('button', { name: 'Vazgeç' }))
  expect(remove).not.toHaveBeenCalled()
  expect(onDeleted).not.toHaveBeenCalled()

  fireEvent.click(deleteButton)
  fireEvent.click(await screen.findByRole('button', { name: 'Evet, dosyayı sil' }))
  await waitFor(() => expect(onDeleted).toHaveBeenCalledTimes(1))
  expect(remove).toHaveBeenCalledExactlyOnceWith(file.id)
})

it('US-035: sıradan ekip üyesi başkasının dosyasını silemez', () => {
  mount(10)
  expect(screen.queryByRole('button', { name: 'rapor.pdf dosyasını sil' })).toBeNull()
})
