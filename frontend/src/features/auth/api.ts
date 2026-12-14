import { api } from '@/lib/api'
import type { LoginResponse, User } from '@/types/api'

export interface RegisterInput {
  full_name: string
  email: string
  password: string
}

export interface LoginInput {
  email: string
  password: string
}

export interface UpdateProfileInput {
  full_name?: string
  theme?: 'LIGHT' | 'DARK'
}

export interface ForgotPasswordResponse {
  message: string
}

export interface ResetPasswordInput {
  token: string
  new_password: string
}

// Sözleşme 3.1 – 3.8
export const authApi = {
  register: (input: RegisterInput) => api.post<User>('/auth/register', input),
  login: (input: LoginInput) => api.post<LoginResponse>('/auth/login', input),
  logout: () => api.post<void>('/auth/logout'),
  me: () => api.get<User>('/auth/me'),
  updateProfile: (input: UpdateProfileInput) => api.patch<User>('/auth/me', input),
  uploadAvatar: (file: File) => {
    const formData = new FormData()
    formData.append('file', file)
    // api.put gövdeyi JSON'a çevirir ve dosya {} olarak gider (#400); FormData upload ile gönderilir
    return api.upload<User>('/auth/me/avatar', formData, undefined, 'PUT')
  },
  forgotPassword: (email: string) =>
    api.post<ForgotPasswordResponse>('/auth/password/forgot', { email }),
  resetPassword: (input: ResetPasswordInput) =>
    api.post<void>('/auth/password/reset', input),
}
