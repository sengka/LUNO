// @vitest-environment jsdom
import { afterEach, beforeAll, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { toast } from 'sonner'
import { useAuth } from '@/features/auth/auth-context'
import { ApiError } from '@/lib/api'
import { membersApi } from './members-api'
import { ProjectMembers } from './ProjectMembers'
import { useIsProjectAdmin } from './useIsProjectAdmin'
import type { ProjectMember } from './member-types'

vi.mock('@/features/auth/auth-context', () => ({ useAuth: vi.fn() }))
vi.mock('./useIsProjectAdmin', () => ({ useIsProjectAdmin: vi.fn() }))

beforeAll(() => {
  // Radix Select jsdom'da bu tarayıcı yöntemlerini bekler
  Element.prototype.hasPointerCapture ??= () => false
  Element.prototype.scrollIntoView ??= () => {}
})
afterEach(() => { cleanup(); vi.restoreAllMocks() })

const member = (id: number, name: string, role: ProjectMember['project_role']): ProjectMember => ({
  user: { id, full_name: name, avatar_url: null },
  email: `${id}@ornek.com`,
  system_role: 'EKIP_UYESI',
  project_role: role,
  technical_role: null,
  capacity_points: null,
  joined_at: '2026-12-14T09:00:00Z',
})

function mount(isProjectAdmin: boolean) {
  vi.mocked(useAuth).mockReturnValue({ user: { id: 1 }, isAdmin: false } as ReturnType<typeof useAuth>)
  vi.mocked(useIsProjectAdmin).mockReturnValue(isProjectAdmin)
  vi.spyOn(membersApi, 'list').mockResolvedValue([member(1, 'Aybüke', 'YONETICI'), member(2, 'Esma', 'EKIP_UYESI')])
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <ProjectMembers projectId={7} />
    </QueryClientProvider>,
  )
}

it('ekip üyesi proje rolünü yazı olarak görür; düzenleme ve ekleme formu yoktur', async () => {
  mount(false)
  await screen.findByText('Esma')
  expect(screen.getByRole('columnheader', { name: 'Proje rolü' })).toBeTruthy()
  expect(screen.queryByRole('combobox', { name: 'Esma proje rolü' })).toBeNull()
  expect(screen.getAllByText('Yönetici').length).toBeGreaterThan(0)
  expect(screen.queryByRole('button', { name: 'Üye ekle' })).toBeNull()
})

it('proje yöneticisi üye eklerken varsayılan olarak EKIP_UYESI gönderir', async () => {
  const add = vi.spyOn(membersApi, 'add').mockResolvedValue(member(3, 'Yeni', 'EKIP_UYESI'))
  mount(true)
  await screen.findByText('Esma')
  fireEvent.change(screen.getByLabelText('E-posta'), { target: { value: 'yeni@ornek.com' } })
  fireEvent.click(screen.getByRole('button', { name: 'Üye ekle' }))
  await waitFor(() => expect(add).toHaveBeenCalledExactlyOnceWith(7, { email: 'yeni@ornek.com', project_role: 'EKIP_UYESI' }))
})

it('proje yöneticisi üyenin rolünü değiştirir; son yönetici hatasını açıklar', async () => {
  const update = vi.spyOn(membersApi, 'update')
    .mockResolvedValueOnce(member(2, 'Esma', 'YONETICI'))
    .mockRejectedValueOnce(new ApiError(400, { code: 'LAST_PROJECT_ADMIN', message: 'x', fields: null, details: null }))
  const error = vi.spyOn(toast, 'error')
  mount(true)

  fireEvent.click(await screen.findByRole('combobox', { name: 'Esma proje rolü' }))
  fireEvent.click(await screen.findByRole('option', { name: 'Yönetici' }))
  await waitFor(() => expect(update).toHaveBeenCalledWith(7, 2, { project_role: 'YONETICI' }))

  fireEvent.click(screen.getByRole('combobox', { name: 'Aybüke proje rolü' }))
  fireEvent.click(await screen.findByRole('option', { name: 'Ekip Üyesi' }))
  await waitFor(() => expect(update).toHaveBeenLastCalledWith(7, 1, { project_role: 'EKIP_UYESI' }))
  await waitFor(() => expect(error).toHaveBeenCalledWith('Projenin son yöneticisi ekip üyesi yapılamaz.'))
})
