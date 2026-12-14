import { useState, type ChangeEvent, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { UploadIcon } from 'lucide-react'
import { toast } from 'sonner'
import { UserAvatar } from '@/components/UserAvatar'
import { FormField } from '@/components/form/FormField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { authApi } from '@/features/auth/api'
import { useAuth } from '@/features/auth/auth-context'
import { ApiError } from '@/lib/api'
import { ROLE_LABELS } from '@/types/api'

const MAX_AVATAR_BYTES = 2 * 1024 * 1024

// US-028 / FR-009 (sözleşme 3.5 – 3.6): Profil düzenleme ekranı
export function ProfilePage() {
  const { user } = useAuth()
  const queryClient = useQueryClient()
  const [fullName, setFullName] = useState(user?.full_name ?? '')
  const [nameError, setNameError] = useState<string | null>(null)
  const [avatarError, setAvatarError] = useState<string | null>(null)

  const updateProfile = useMutation({
    mutationFn: (name: string) => authApi.updateProfile({ full_name: name }),
    onSuccess: (updated) => {
      setNameError(null)
      queryClient.setQueryData(['auth', 'me'], updated)
      void queryClient.invalidateQueries({ queryKey: ['auth'] })
      toast.success('Profil bilgilerin güncellendi.')
    },
    onError: (error) => {
      setNameError(
        error instanceof ApiError
          ? (error.fields?.full_name ?? error.message)
          : 'Profil güncellenemedi. Lütfen tekrar dene.',
      )
    },
  })

  const uploadAvatar = useMutation({
    mutationFn: (file: File) => authApi.uploadAvatar(file),
    onSuccess: (updated) => {
      setAvatarError(null)
      queryClient.setQueryData(['auth', 'me'], updated)
      void queryClient.invalidateQueries({ queryKey: ['auth'] })
      toast.success('Profil fotoğrafın güncellendi.')
    },
    onError: (error) => {
      setAvatarError(
        error instanceof ApiError ? error.message : 'Profil fotoğrafı yüklenemedi.',
      )
    },
  })

  if (!user) return null

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = fullName.trim()
    if (trimmed.length < 2 || trimmed.length > 100) {
      setNameError('Ad soyad 2 ile 100 karakter arasında olmalıdır.')
      return
    }
    setNameError(null)
    updateProfile.mutate(trimmed)
  }

  const handleAvatarChange = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    event.target.value = ''
    if (!file) return

    if (!['image/png', 'image/jpeg'].includes(file.type)) {
      setAvatarError('Profil fotoğrafı PNG veya JPG olmalıdır.')
      return
    }
    if (file.size > MAX_AVATAR_BYTES) {
      setAvatarError('Profil fotoğrafı en fazla 2 MB olabilir.')
      return
    }
    setAvatarError(null)
    uploadAvatar.mutate(file)
  }

  return (
    <div className="grid max-w-2xl gap-6">
      <header className="grid gap-1">
        <h1 className="text-2xl font-semibold text-brand">Profilim</h1>
        <p className="text-sm text-muted-foreground">
          Ad soyad ve profil fotoğrafı bilgilerini buradan güncelleyebilirsin.
        </p>
      </header>

      <section className="grid gap-5 rounded-xl border bg-card p-6">
        <div className="flex flex-wrap items-center gap-4">
          <UserAvatar user={user} className="size-16" />
          <div className="grid gap-1">
            <p className="font-semibold">{user.full_name}</p>
            <p className="text-sm text-muted-foreground">{user.email}</p>
            <p className="text-xs text-muted-foreground">{ROLE_LABELS[user.role]}</p>
          </div>
          <label className="ml-auto inline-flex cursor-pointer items-center gap-2 rounded-md border px-3 py-2 text-sm font-medium hover:bg-muted">
            <UploadIcon className="size-4" />
            {uploadAvatar.isPending ? 'Yükleniyor…' : 'Fotoğraf değiştir'}
            <input
              type="file"
              accept="image/png,image/jpeg"
              className="sr-only"
              disabled={uploadAvatar.isPending}
              onChange={handleAvatarChange}
            />
          </label>
        </div>

        {avatarError && (
          <Alert variant="destructive" role="alert">
            <AlertDescription>{avatarError}</AlertDescription>
          </Alert>
        )}
      </section>

      <form onSubmit={handleSubmit} noValidate className="grid gap-4 rounded-xl border bg-card p-6">
        <h2 className="text-lg font-semibold">Kişisel bilgiler</h2>

        <FormField id="profile-full-name" label="Ad soyad" error={nameError ?? undefined}>
          <Input
            id="profile-full-name"
            value={fullName}
            onChange={(e) => setFullName(e.target.value)}
            disabled={updateProfile.isPending}
            aria-invalid={!!nameError}
          />
        </FormField>

        <FormField id="profile-email" label="E-posta">
          <Input id="profile-email" value={user.email} disabled />
        </FormField>

        <Button type="submit" disabled={updateProfile.isPending} className="justify-self-start">
          {updateProfile.isPending ? 'Kaydediliyor…' : 'Değişiklikleri kaydet'}
        </Button>
      </form>
    </div>
  )
}
