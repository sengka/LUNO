import type { ApiErrorBody } from '@/types/api'
import { getToken } from '@/lib/token'

const API_URL = import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1'

// Backend'in döndürdüğü "/api/v1/..." gibi kök-göreli dosya yollarını (ör. avatar_url)
// backend adresine göre tamamlar. Aksi halde tarayıcı bunları frontend adresine göre
// çözer ve canlıda resim yüklenmez.
export function apiAssetUrl(url: string): string {
  if (!url.startsWith('/') || url.startsWith('//')) return url
  // VITE_API_URL göreliyse ("/api/v1") aynı sitedeyiz; yol zaten doğru çözülür.
  if (!/^https?:\/\//.test(API_URL)) return url
  return new URL(url, API_URL).toString()
}

// Backend'in ortak hata formatını (sözleşme 1.5) taşıyan hata sınıfı
export class ApiError extends Error {
  status: number
  code: string
  fields: Record<string, string> | null
  details: unknown

  constructor(status: number, body: ApiErrorBody['error']) {
    super(body.message)
    this.status = status
    this.code = body.code
    this.fields = body.fields
    this.details = body.details
  }
}

// Oturum düşünce (401) ne yapılacağını AuthProvider belirler
let onUnauthorized: (() => void) | null = null

export function setUnauthorizedHandler(handler: (() => void) | null) {
  onUnauthorized = handler
}

type Method = 'GET' | 'POST' | 'PATCH' | 'PUT' | 'DELETE'

const networkError = () =>
  new ApiError(0, {
    code: 'NETWORK_ERROR',
    message: 'Sunucuya ulaşılamadı. İnternet bağlantını kontrol et.',
    fields: null,
    details: null,
  })

// Başarısız yanıtı sözleşmedeki hata biçimine çevirir (normal istek, yükleme ve indirme için ortak)
function toApiError(status: number, data: unknown, hadToken: boolean) {
  // Token'lı bir istek 401 aldıysa oturum bitmiştir. Girişteki 401 (hatalı şifre) bu değil.
  if (status === 401 && hadToken) onUnauthorized?.()

  const error = (data as ApiErrorBody | null)?.error
  return new ApiError(
    status,
    error ?? {
      code: 'INTERNAL_ERROR',
      message: 'Beklenmeyen bir hata oluştu.',
      fields: null,
      details: null,
    },
  )
}

function authHeaders(): Record<string, string> {
  const token = getToken()
  return token ? { Authorization: `Bearer ${token}` } : {}
}

async function request<T>(method: Method, path: string, body?: unknown, options?: { signal?: AbortSignal }): Promise<T> {
  const headers = authHeaders()
  if (body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: options?.signal,
    })
  } catch {
    throw networkError()
  }

  if (response.status === 204) return undefined as T

  const data = await response.json().catch(() => null)
  if (!response.ok) throw toApiError(response.status, data, 'Authorization' in headers)
  return data as T
}

// multipart/form-data yükleme. fetch yükleme ilerlemesini vermediği için XMLHttpRequest kullanılır.
// FormData (dosya) gönderir. JSON'a çevrilmez; Content-Type'ı tarayıcı sınır (boundary) ile ekler.
// Varsayılan POST; profil fotoğrafı gibi PUT bekleyen uçlar için method verilir (#400).
function upload<T>(
  path: string,
  formData: FormData,
  onProgress?: (percent: number) => void,
  method: 'POST' | 'PUT' = 'POST',
): Promise<T> {
  const headers = authHeaders()

  return new Promise<T>((resolve, reject) => {
    const xhr = new XMLHttpRequest()
    xhr.open(method, `${API_URL}${path}`)
    for (const [name, value] of Object.entries(headers)) xhr.setRequestHeader(name, value)

    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress?.(Math.round((event.loaded / event.total) * 100))
    }
    xhr.onerror = () => reject(networkError())
    xhr.onload = () => {
      let data: unknown = null
      try {
        data = xhr.responseText ? JSON.parse(xhr.responseText) : null
      } catch {
        data = null
      }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data as T)
      else reject(toApiError(xhr.status, data, 'Authorization' in headers))
    }

    xhr.send(formData)
  })
}

// Content-Disposition: attachment; filename="..."; filename*=UTF-8''...
function filenameFromHeader(header: string | null) {
  if (!header) return null
  const encoded = /filename\*=UTF-8''([^;]+)/i.exec(header)
  if (encoded) {
    try { return decodeURIComponent(encoded[1]) } catch { /* Geçersiz başlıkta güvenli yedek ad kullanılır. */ }
  }
  const plain = /filename="?([^";]+)"?/i.exec(header)
  return plain ? plain[1] : null
}

// Token gerektiren dosyayı indirip tarayıcıya kaydettirir (düz bağlantı Authorization başlığı gönderemez).
// Varsayılan GET; sprint raporu gibi gövdeli istekler için method: 'POST' ve body verilir.
// Cevap başlıklarını döndürür (ör. X-Report-AI); başlık backend'de CORS ile açılmış olmalıdır.
async function download(
  path: string,
  fallbackName: string,
  expected?: { contentType: string; extension: string },
  init?: { method?: 'GET' | 'POST'; body?: unknown },
): Promise<Headers> {
  const headers = authHeaders()
  if (init?.body !== undefined) headers['Content-Type'] = 'application/json'

  let response: Response
  try {
    response = await fetch(`${API_URL}${path}`, {
      method: init?.method ?? 'GET',
      headers,
      body: init?.body !== undefined ? JSON.stringify(init.body) : undefined,
    })
  } catch {
    throw networkError()
  }
  if (!response.ok) {
    const data = await response.json().catch(() => null)
    throw toApiError(response.status, data, 'Authorization' in headers)
  }

  // Başlık CORS ile açılmadıysa okunamaz; o zaman listedeki dosya adı kullanılır
  if (expected && response.headers.get('Content-Type')?.split(';')[0].trim().toLowerCase() !== expected.contentType) {
    throw new Error('Sunucu beklenen rapor dosyası yerine farklı bir yanıt döndürdü. Lütfen tekrar dene.')
  }
  const rawName = filenameFromHeader(response.headers.get('Content-Disposition')) ?? fallbackName
  let name = Array.from(rawName, char => char.charCodeAt(0) < 32 || char.charCodeAt(0) === 127 || char === '/' || char === '\\' ? '_' : char).join('')
  if (expected && !name.toLowerCase().endsWith(`.${expected.extension}`)) name = fallbackName
  const blob = await response.blob()
  if (expected && blob.size === 0) throw new Error('Rapor dosyası boş. Lütfen tekrar dene.')
  if (expected) {
    const signature = new Uint8Array(await blob.slice(0, 5).arrayBuffer())
    const valid = expected.extension === 'pdf'
      ? String.fromCharCode(...signature) === '%PDF-'
      : signature[0] === 0x50 && signature[1] === 0x4b && signature[2] === 0x03 && signature[3] === 0x04
    if (!valid) throw new Error('Geçerli bir rapor dosyası alınamadı. Lütfen tekrar dene.')
  }
  const url = URL.createObjectURL(blob)
  const link = document.createElement('a')
  link.href = url
  link.download = name
  try {
    document.body.append(link)
    link.click()
  } finally {
    link.remove()
    setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  return response.headers
}

export const api = {
  get: <T>(path: string, options?: { signal?: AbortSignal }) => request<T>('GET', path, undefined, options),
  post: <T>(path: string, body?: unknown) => request<T>('POST', path, body),
  patch: <T>(path: string, body?: unknown) => request<T>('PATCH', path, body),
  put: <T>(path: string, body?: unknown) => request<T>('PUT', path, body),
  delete: <T>(path: string) => request<T>('DELETE', path),
  upload,
  download,
}
