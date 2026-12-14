// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { api } from '@/lib/api'
import { ReportDownloads } from './ReportDownloads'
afterEach(() => { cleanup(); vi.restoreAllMocks() })
it('seçili dönem/tarihi gönderir; beklerken tekrarlı indirmeyi engeller', async () => {
  let done!: () => void
  const download = vi.spyOn(api, 'download').mockImplementation(() => new Promise<Headers>(resolve => { done = () => resolve(new Headers()) }))
  render(<ReportDownloads projectId={7} report="PERIOD" filters={{ period: 'MONTHLY', date: '2026-12-13' }} />)
  fireEvent.click(screen.getByRole('button', { name: 'Excel indir' }))
  expect(download.mock.calls[0][0]).toBe('/projects/7/reports/export?report=PERIOD&format=XLSX&period=MONTHLY&date=2026-12-13')
  expect(screen.getByRole('button', { name: 'PDF indir' }).hasAttribute('disabled')).toBe(true)
  fireEvent.click(screen.getByRole('button', { name: 'PDF indir' }))
  expect(download).toHaveBeenCalledTimes(1)
  done()
  await waitFor(() => expect(screen.queryByRole('status')).toBeNull())
})
it('kişi raporunda sprint filtresini ve PDF türünü kullanır; hatadan sonra tekrar denenebilir', async () => {
  const download = vi.spyOn(api, 'download').mockRejectedValueOnce(new Error('Sunucuya ulaşılamadı.')).mockResolvedValue(new Headers())
  render(<ReportDownloads projectId={7} report="MEMBERS" filters={{ sprint_id: '3' }} />)
  fireEvent.click(screen.getByRole('button', { name: 'PDF indir' }))
  await screen.findByRole('alert')
  expect(download.mock.calls[0][0]).toBe('/projects/7/reports/export?report=MEMBERS&format=PDF&sprint_id=3')
  fireEvent.click(screen.getByRole('button', { name: 'PDF indir' }))
  await waitFor(() => expect(download).toHaveBeenCalledTimes(2))
})
