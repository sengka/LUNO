import { ApiError } from '@/lib/api'
import type { Role } from '@/types/api'

// #388: projede seçilebilen roller
export const PROJECT_ROLES: Role[] = ['YONETICI', 'EKIP_UYESI']

// Sözleşme 5.11: projenin son yöneticisi ekip üyesi yapılamaz (400 LAST_PROJECT_ADMIN)
export function projectRoleErrorMessage(error: unknown) {
  if (error instanceof ApiError && error.code === 'LAST_PROJECT_ADMIN') {
    return 'Projenin son yöneticisi ekip üyesi yapılamaz.'
  }
  return error instanceof ApiError ? error.message : 'Proje rolü güncellenemedi. Lütfen tekrar dene.'
}
