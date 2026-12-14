import { ApiError } from '@/lib/api'

interface UserSummary {
  id: number
  full_name: string
  avatar_url: string | null
}

// Sözleşme 6.6: 409 CAPACITY_EXCEEDED yanıtındaki details
export interface CapacityExceededDetails {
  user: UserSummary
  current_points: number
  task_points: number
  total_points: number
  capacity_points: number
  // US-050: kapasitesi uygun üyeler (boş liste dönebilir)
  suggested_members: { user: UserSummary; total_points: number; capacity_points: number | null }[]
}

export interface CapacityWarning {
  message: string
  details: CapacityExceededDetails
}

// Hata kapasite aşımıysa uyarı bilgilerini döndürür, değilse null
export function capacityWarningFrom(error: unknown): CapacityWarning | null {
  if (!(error instanceof ApiError) || error.code !== 'CAPACITY_EXCEEDED') return null
  const details = error.details as CapacityExceededDetails | null
  if (!details?.user) return null
  return { message: error.message, details: { ...details, suggested_members: details.suggested_members ?? [] } }
}
