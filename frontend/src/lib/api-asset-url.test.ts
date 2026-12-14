import { describe, expect, it } from 'vitest'
import { apiAssetUrl } from '@/lib/api'

describe('apiAssetUrl', () => {
  it('kök-göreli yolu backend adresine göre tamamlar', () => {
    const api = new URL(import.meta.env.VITE_API_URL ?? 'http://localhost:8000/api/v1')
    expect(apiAssetUrl('/api/v1/auth/avatars/user_1_abc.png')).toBe(
      `${api.origin}/api/v1/auth/avatars/user_1_abc.png`,
    )
  })

  it('tam adresleri olduğu gibi bırakır', () => {
    expect(apiAssetUrl('https://cdn.example.com/a.png')).toBe('https://cdn.example.com/a.png')
    expect(apiAssetUrl('data:image/png;base64,AAAA')).toBe('data:image/png;base64,AAAA')
  })
})
