// @vitest-environment jsdom
import { afterEach, expect, it, vi } from 'vitest'
import { authApi } from '@/features/auth/api'
import { api } from './api'

interface FakeXhr {
  method: string
  url: string
  headers: Record<string, string>
  body: unknown
}

const sent: FakeXhr[] = []

class FakeXMLHttpRequest {
  status = 200
  responseText = '{"id":1}'
  upload = { onprogress: null }
  onload: (() => void) | null = null
  onerror: (() => void) | null = null
  private record: FakeXhr = { method: '', url: '', headers: {}, body: undefined }
  open(method: string, url: string) {
    this.record.method = method
    this.record.url = url
  }
  setRequestHeader(name: string, value: string) {
    this.record.headers[name] = value
  }
  send(body: unknown) {
    this.record.body = body
    sent.push(this.record)
    this.onload?.()
  }
}

afterEach(() => {
  sent.length = 0
  vi.unstubAllGlobals()
  localStorage.clear()
})

it('#400: profil fotoğrafı PUT ile ve FormData olarak gönderilir', async () => {
  vi.stubGlobal('XMLHttpRequest', FakeXMLHttpRequest)
  localStorage.setItem('luno_token', 'test-token')
  const file = new File(['foto'], 'avatar.png', { type: 'image/png' })

  await authApi.uploadAvatar(file)

  expect(sent).toHaveLength(1)
  expect(sent[0].method).toBe('PUT')
  expect(sent[0].url).toMatch(/\/auth\/me\/avatar$/)
  expect(sent[0].body).toBeInstanceOf(FormData)
  expect((sent[0].body as FormData).get('file')).toBe(file)
  expect(sent[0].headers).not.toHaveProperty('Content-Type')
  expect(sent[0].headers.Authorization).toBe('Bearer test-token')
})

it('upload varsayılan olarak POST kullanır (dosya yükleme değişmez)', async () => {
  vi.stubGlobal('XMLHttpRequest', FakeXMLHttpRequest)
  const form = new FormData()
  form.append('file', new File(['x'], 'rapor.pdf'))

  await api.upload('/projects/1/files', form)

  expect(sent[0].method).toBe('POST')
  expect(sent[0].body).toBe(form)
})
