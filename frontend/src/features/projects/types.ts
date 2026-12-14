import type { Role } from '@/types/api'

export interface Project {
  id: number
  name: string
  description: string | null
  start_date: string
  end_date: string
  progress_percent: number
  member_count: number
  created_by: {
    id: number
    full_name: string
    avatar_url: string | null
  } | null
  created_at: string
  updated_at: string
  // Giriş yapan kullanıcının bu projedeki rolü (#388); yetki buna göre belirlenir
  my_role: Role | null
}

export interface UpdateProjectInput {
  name?: string
  description?: string | null
  start_date?: string
  end_date?: string
}

export interface CreateProjectInput {
  name: string
  description: string | null
  start_date: string
  end_date: string
}