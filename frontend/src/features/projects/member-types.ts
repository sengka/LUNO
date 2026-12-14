import type { Role } from '@/types/api'

export interface ProjectMember {
  user: {
    id: number
    full_name: string
    avatar_url: string | null
  }
  email: string
  system_role: Role
  // Üyenin bu projedeki rolü (#388); yetkiyi bu alan belirler, system_role yalnızca bilgi içindir
  project_role: Role
  technical_role: string | null
  capacity_points: number | null
  joined_at: string
}

export interface AddMemberInput {
  email: string
  technical_role?: string
  // Gönderilmezse üye EKIP_UYESI olarak eklenir (#388)
  project_role?: Role
}

// Sözleşme 5.11: gönderilen alanlar güncellenir; capacity_points: null kapasite sınırını kaldırır
export interface UpdateMemberInput {
  technical_role?: string | null
  capacity_points?: number | null
  // null gönderilemez; projenin son yöneticisi düşürülürse 400 LAST_PROJECT_ADMIN (#388)
  project_role?: Role
}

export interface ProjectInvite {
  invite_url: string
  expires_at: string
}
