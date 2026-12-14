// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { api, ApiError } from './api'

const pdfType = 'application/pdf'
const expected = { contentType: pdfType, extension: 'pdf' }
afterEach(() => { vi.useRealTimers(); vi.restoreAllMocks(); vi.unstubAllGlobals(); localStorage.clear() })
function setup(response: Response) {
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(response))
  const create = vi.fn().mockReturnValue('blob:test')
  const revoke = vi.fn()
  Object.defineProperty(URL, 'createObjectURL', { value: create, configurable: true })
  Object.defineProperty(URL, 'revokeObjectURL', { value: revoke, configurable: true })
  const click = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
  return { create, revoke, click }
}
it('PDF dosyasını doğru adla indirir ve geçici URL ile bağlantıyı temizler', async () => {
  vi.useFakeTimers()
  localStorage.setItem('luno_token', 'isolated-test-token')
  const { click, revoke } = setup(new Response('%PDF-1.7 test', { headers: { 'Content-Type': pdfType, 'Content-Disposition': "attachment; filename*=UTF-8''rapor-%C3%B6zet.pdf" } }))
  let filename = ''
  click.mockImplementation(function (this: HTMLAnchorElement) { filename = this.download })
  await api.download('/export', 'rapor.pdf', expected)
  expect(vi.mocked(fetch).mock.calls[0][1]?.headers).toEqual({ Authorization: 'Bearer isolated-test-token' })
  expect(filename).toBe('rapor-özet.pdf')
  expect(document.querySelector('a[download]')).toBeNull()
  vi.runAllTimers()
  expect(revoke).toHaveBeenCalledWith('blob:test')
})
it('Excel MIME türünü ve ZIP imzasını doğrular', async () => {
  const mime = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'
  const { click } = setup(new Response(new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0]), { headers: { 'Content-Type': mime } }))
  await api.download('/export', 'rapor.xlsx', { contentType: mime, extension: 'xlsx' })
  expect(click).toHaveBeenCalledOnce()
})
it('JSON hata yanıtını dosyaya dönüştürmez ve ortak API hatasını korur', async () => {
  const { create } = setup(new Response(JSON.stringify({ error: { code: 'FORBIDDEN', message: 'Yetkiniz yok.', fields: null, details: null } }), { status: 403, headers: { 'Content-Type': 'application/json' } }))
  await expect(api.download('/export', 'rapor.pdf', expected)).rejects.toBeInstanceOf(ApiError)
  expect(create).not.toHaveBeenCalled()
})
it.each(['application/json', pdfType])('200 dönen JSON, %s başlığında bile indirilmez', async contentType => {
  const { create } = setup(new Response('{"error":"failure"}', { headers: { 'Content-Type': contentType } }))
  await expect(api.download('/export', 'rapor.pdf', expected)).rejects.toThrow()
  expect(create).not.toHaveBeenCalled()
})
it('yanlış uzantı ve bozuk kodlanmış adda güvenli yedek ad kullanır', async () => {
  const { click } = setup(new Response('%PDF-test', { headers: { 'Content-Type': pdfType, 'Content-Disposition': "attachment; filename*=UTF-8''%ZZ; filename=report.html" } }))
  let filename = ''
  click.mockImplementation(function (this: HTMLAnchorElement) { filename = this.download })
  await api.download('/export', 'rapor.pdf', expected)
  expect(filename).toBe('rapor.pdf')
})
it('sprint raporu için POST ile JSON gövde gönderir ve cevap başlıklarını döndürür (sözleşme 11.5)', async () => {
  localStorage.setItem('luno_token', 'isolated-test-token')
  const mime = 'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
  const { click } = setup(new Response(new Uint8Array([0x50, 0x4b, 0x03, 0x04, 0]), { headers: { 'Content-Type': mime, 'X-Report-AI': 'false' } }))
  const body = { meetings: [], live_env_note: 'not' }
  const headers = await api.download('/sprints/3/report', 'rapor.docx', { contentType: mime, extension: 'docx' }, { method: 'POST', body })
  const init = vi.mocked(fetch).mock.calls[0][1]
  expect(init?.method).toBe('POST')
  expect(init?.body).toBe(JSON.stringify(body))
  expect(init?.headers).toEqual({ Authorization: 'Bearer isolated-test-token', 'Content-Type': 'application/json' })
  expect(headers.get('X-Report-AI')).toBe('false')
  expect(click).toHaveBeenCalledOnce()
})
