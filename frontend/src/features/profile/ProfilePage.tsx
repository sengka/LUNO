import { useState, type ChangeEvent, type FormEvent } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { Link } from 'react-router'
import { CalendarDaysIcon, UploadIcon } from 'lucide-react'
import { toast } from 'sonner'
import { UserAvatar } from '@/components/UserAvatar'
import { FormField } from '@/components/form/FormField'
import { Alert, AlertDescription } from '@/components/ui/alert'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { authApi } from '@/features/auth/api'
import { useAuth } from '@/features/auth/auth-context'
import { api, ApiError } from '@/lib/api'
import { projectsApi } from '@/features/projects/api'
import { statuses } from '@/pages/report-statuses'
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
    <div className="grid gap-6">
      <header className="grid gap-1">
        <h1 className="text-3xl font-bold text-brand">Profilim</h1>
        <p className="text-sm text-muted-foreground">
          Ad soyad ve profil fotoğrafı bilgilerini buradan güncelleyebilirsin.
        </p>
      </header>

      <div className="grid items-start gap-6 lg:grid-cols-3">
        <div className="grid gap-6 lg:col-span-2">
          {/* Kapak alanı: mor geçişli şerit ve büyük avatar */}
          <section className="overflow-hidden rounded-2xl bg-card shadow-sm">
            <div className="h-28 bg-gradient-to-r from-sidebar via-[#5B4BB8] to-[#C4A6F2]" aria-hidden="true" />
            <div className="flex flex-wrap items-end gap-4 px-6 pb-6">
              <UserAvatar user={user} className="-mt-12 size-24 border-4 border-card shadow-sm [&_[data-slot=avatar-fallback]]:text-3xl [&_[data-slot=avatar-fallback]]:font-bold" />
              <div className="grid min-w-0 flex-1 gap-0.5 pt-3">
                <p className="truncate font-heading text-2xl font-bold text-brand">{user.full_name}</p>
                <p className="truncate text-sm text-muted-foreground">{user.email}</p>
                <p className="flex items-center gap-1.5 text-xs font-semibold text-muted-foreground">
                  <CalendarDaysIcon className="size-3.5" />
                  {memberSince(user.created_at)} tarihinden beri üye
                </p>
              </div>
              <label className="inline-flex cursor-pointer items-center gap-2 rounded-lg border px-3 py-2 text-sm font-bold hover:bg-muted">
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
              <div className="px-6 pb-6">
                <Alert variant="destructive" role="alert">
                  <AlertDescription>{avatarError}</AlertDescription>
                </Alert>
              </div>
            )}
          </section>

          <form onSubmit={handleSubmit} noValidate className="grid gap-4 rounded-2xl bg-card p-6 shadow-sm">
            <h2 className="text-lg font-semibold text-brand">Kişisel bilgiler</h2>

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

        <div className="grid content-start gap-6">
          <TaskSummaryCard />
          <MyProjectsCard />
        </div>
      </div>
    </div>
  )
}

const memberSinceFormat = new Intl.DateTimeFormat('tr-TR', { month: 'long', year: 'numeric' })
function memberSince(value: string) {
  const date = new Date(value)
  return Number.isNaN(date.getTime()) ? '—' : memberSinceFormat.format(date)
}

interface DashboardCounts {
  my_task_counts: Record<string, number>
}

const STATUS_DOTS: Record<string, string> = {
  TODO: 'bg-[#8C7CF0]',
  IN_PROGRESS: 'bg-primary',
  REVIEW_TESTING: 'bg-[#E8A317]',
  DONE: 'bg-[#2FA463]',
}

// Kontrol Paneli ile aynı veri ve anahtar: ek istek atılmaz
function TaskSummaryCard() {
  const q = useQuery({ queryKey: ['tasks', 'dashboard'], queryFn: () => api.get<DashboardCounts>('/dashboard') })
  return (
    <section className="grid gap-3 rounded-2xl bg-card p-5 shadow-sm">
      <h2 className="text-lg font-semibold text-brand">Görev özetim</h2>
      {q.isPending && <p role="status" className="text-sm text-muted-foreground">Yükleniyor…</p>}
      {q.isError && <p className="text-sm text-muted-foreground">Görev özeti alınamadı.</p>}
      {q.isSuccess && (
        <dl className="grid grid-cols-2 gap-3">
          {statuses.map(([key, label]) => (
            <div key={key} className="rounded-xl bg-secondary/60 p-3">
              <dt className="flex items-center gap-1.5 text-xs font-bold text-muted-foreground">
                <span className={`size-2 rounded-full ${STATUS_DOTS[key]}`} aria-hidden="true" />
                {label}
              </dt>
              <dd className="font-heading text-2xl font-bold text-brand">{q.data.my_task_counts[key] ?? 0}</dd>
            </div>
          ))}
        </dl>
      )}
    </section>
  )
}

// #388: her projedeki rol (Yönetici / Ekip Üyesi)
function MyProjectsCard() {
  const q = useQuery({ queryKey: ['projects', 'list', 1], queryFn: () => projectsApi.list(1), retry: false })
  return (
    <section className="grid gap-3 rounded-2xl bg-card p-5 shadow-sm">
      <div className="flex items-baseline justify-between">
        <h2 className="text-lg font-semibold text-brand">Projelerim ve rollerim</h2>
        <Link to="/projeler" className="text-sm font-bold text-primary hover:text-brand">Tümü</Link>
      </div>
      {q.isPending && <p role="status" className="text-sm text-muted-foreground">Yükleniyor…</p>}
      {q.isError && <p className="text-sm text-muted-foreground">Projeler alınamadı.</p>}
      {q.isSuccess && q.data.items.length === 0 && (
        <p className="text-sm text-muted-foreground">Henüz bir projen yok.</p>
      )}
      {q.isSuccess && q.data.items.length > 0 && (
        <ul className="grid">
          {q.data.items.map((project) => (
            <li key={project.id} className="border-b last:border-0">
              <Link to={`/projeler/${project.id}`} className="flex items-center gap-3 py-2.5 hover:text-brand">
                <span className="flex-1 truncate font-bold">{project.name}</span>
                {project.my_role && (
                  <span
                    className={
                      project.my_role === 'YONETICI'
                        ? 'rounded-full bg-secondary px-2.5 py-0.5 text-xs font-bold text-secondary-foreground'
                        : 'rounded-full bg-muted px-2.5 py-0.5 text-xs font-bold text-muted-foreground'
                    }
                  >
                    {ROLE_LABELS[project.my_role]}
                  </span>
                )}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
