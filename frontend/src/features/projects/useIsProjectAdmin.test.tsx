// @vitest-environment jsdom
import type { ReactNode } from 'react'
import { afterEach, expect, it, vi } from 'vitest'
import { cleanup, renderHook, waitFor } from '@testing-library/react'
import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { api } from '@/lib/api'
import { useIsProjectAdmin } from './useIsProjectAdmin'

afterEach(() => { cleanup(); vi.restoreAllMocks() })

function wrapper() {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false, gcTime: 0 } } })
  return ({ children }: { children: ReactNode }) => <QueryClientProvider client={client}>{children}</QueryClientProvider>
}

it('projedeki rol YONETICI ise true döner ve proje detayını çeker', async () => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ id: 7, my_role: 'YONETICI' })
  const { result } = renderHook(() => useIsProjectAdmin(7), { wrapper: wrapper() })
  expect(result.current).toBe(false)
  await waitFor(() => expect(result.current).toBe(true))
  expect(get).toHaveBeenCalledWith('/projects/7')
})

it.each([
  ['EKIP_UYESI', 'EKIP_UYESI'],
  ['null', null],
  ['tanımsız (davet yanıtı)', undefined],
])('my_role %s ise false döner', async (_label, role) => {
  const get = vi.spyOn(api, 'get').mockResolvedValue({ id: 7, my_role: role })
  const { result } = renderHook(() => useIsProjectAdmin(7), { wrapper: wrapper() })
  await waitFor(() => expect(get).toHaveBeenCalled())
  await new Promise((r) => setTimeout(r, 0))
  expect(result.current).toBe(false)
})

it('geçersiz proje numarasında istek atmaz ve false döner', () => {
  const get = vi.spyOn(api, 'get')
  const { result } = renderHook(() => useIsProjectAdmin(undefined), { wrapper: wrapper() })
  expect(result.current).toBe(false)
  expect(get).not.toHaveBeenCalled()
})

it('istek hata verirse false döner', async () => {
  const get = vi.spyOn(api, 'get').mockRejectedValue(new Error('403'))
  const { result } = renderHook(() => useIsProjectAdmin(7), { wrapper: wrapper() })
  await waitFor(() => expect(get).toHaveBeenCalled())
  expect(result.current).toBe(false)
})
