// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { toast } from 'sonner'
import { ApiError } from '@/lib/api'
import { sprintsApi } from './api'
import { REPORT_AI_WARNING, SprintReportDialog } from './SprintReportDialog'
import type { Sprint, SprintReportDefaults } from './types'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

const sprint: Sprint = {
  id: 5, project_id: 7, name: 'Sprint 5', goal: null, start_date: '2026-12-01', end_date: '2026-12-14',
  capacity_points: null, total_points: 10, done_points: 4, progress_percent: 40, is_active: true,
}
const defaults: SprintReportDefaults = {
  prepared_by: { full_name: 'Sena Gül Kara', project_role: 'YONETICI' },
  members: [{ id: 1, full_name: 'Sena Gül Kara' }, { id: 2, full_name: 'Aybüke Turgun' }],
  meetings: [
    { type: 'SPRINT_PLANNING', date: '2026-12-01', participant_ids: [1, 2], notes: '' },
    { type: 'SPRINT_REVIEW', date: '2026-12-14', participant_ids: [1, 2], notes: '' },
    { type: 'RETROSPECTIVE', date: '2026-12-14', participant_ids: [1, 2], notes: '' },
  ],
  live_env_note: '',
}

async function openDialog() {
  vi.spyOn(sprintsApi, 'reportDefaults').mockResolvedValue(defaults)
  render(
    <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })}>
      <SprintReportDialog sprint={sprint} />
    </QueryClientProvider>,
  )
  fireEvent.click(screen.getByRole('button', { name: 'Sprint raporu oluştur' }))
  await screen.findByText('Sena Gül Kara (Proje yöneticisi)')
}

it('pencere hazır değerlerle açılır ve istek gövdesini doğru gönderir', async () => {
  const create = vi.spyOn(sprintsApi, 'createReport').mockResolvedValue({ aiFilled: true })
  const success = vi.spyOn(toast, 'success')
  await openDialog()

  expect(sprintsApi.reportDefaults).toHaveBeenCalledWith(5)
  expect((screen.getByLabelText('Tarih', { selector: '#report-SPRINT_PLANNING-date' }) as HTMLInputElement).value).toBe('2026-12-01')
  const retro = screen.getByRole('region', { name: 'Retrospektif' })
  const aybuke = within(retro).getByRole('checkbox', { name: 'Aybüke Turgun' }) as HTMLInputElement
  expect(aybuke.checked).toBe(true)

  fireEvent.click(aybuke)
  fireEvent.change(screen.getByLabelText('Canlı ortam notu (isteğe bağlı)'), { target: { value: '  Dosya yükleme düzeltildi. ' } })
  expect(screen.getByText('972 karakter kaldı')).toBeTruthy()
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))

  await waitFor(() => expect(create).toHaveBeenCalledOnce())
  expect(create).toHaveBeenCalledWith(5, {
    meetings: [
      defaults.meetings[0],
      defaults.meetings[1],
      { type: 'RETROSPECTIVE', date: '2026-12-14', participant_ids: [1], notes: '' },
    ],
    live_env_note: 'Dosya yükleme düzeltildi.',
  })
  await waitFor(() => expect(success).toHaveBeenCalledWith('Sprint raporu indirildi.', expect.anything()))
})

it('X-Report-AI: false gelince yapay zekâ uyarısı gösterir', async () => {
  vi.spyOn(sprintsApi, 'createReport').mockResolvedValue({ aiFilled: false })
  const warning = vi.spyOn(toast, 'warning')
  await openDialog()
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  await waitFor(() => expect(warning).toHaveBeenCalledWith(REPORT_AI_WARNING, expect.anything()))
})

it('429 için sabit mesaj gösterir ve pencere açık kalır', async () => {
  vi.spyOn(sprintsApi, 'createReport').mockRejectedValue(
    new ApiError(429, { code: 'RATE_LIMITED', message: 'x', fields: null, details: null }),
  )
  await openDialog()
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Çok fazla istek, biraz sonra tekrar deneyin.')
  expect(screen.getByRole('dialog')).toBeTruthy()
})

it('katılımcısı olmayan toplantıyla istek atmaz', async () => {
  const create = vi.spyOn(sprintsApi, 'createReport')
  await openDialog()
  const review = screen.getByRole('region', { name: 'Sprint review' })
  for (const box of within(review).getAllByRole('checkbox')) fireEvent.click(box)
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  expect((await screen.findByRole('alert')).textContent).toContain('Sprint review için en az bir katılımcı seç.')
  expect(create).not.toHaveBeenCalled()
})

it('rapor hazırlanırken bekleme mesajı gösterir ve düğmeleri kapatır', async () => {
  let finish!: (value: { aiFilled: boolean }) => void
  vi.spyOn(sprintsApi, 'createReport').mockImplementation(() => new Promise((resolve) => { finish = resolve }))
  await openDialog()
  fireEvent.click(screen.getByRole('button', { name: 'Oluştur' }))
  expect((await screen.findByText('Rapor hazırlanıyor, bu 10-30 saniye sürebilir.'))).toBeTruthy()
  expect((screen.getByRole('button', { name: 'Hazırlanıyor…' }) as HTMLButtonElement).disabled).toBe(true)
  expect(screen.queryByRole('button', { name: 'Kapat' })).toBeNull()
  finish({ aiFilled: true })
  await waitFor(() => expect(screen.queryByRole('dialog')).toBeNull())
})
