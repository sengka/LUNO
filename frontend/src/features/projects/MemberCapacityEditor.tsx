import { useState, type FormEvent } from 'react'
import { useMutation, useQueryClient } from '@tanstack/react-query'
import { CheckIcon, Loader2Icon, PencilIcon, XIcon } from 'lucide-react'
import { toast } from 'sonner'
import { Button } from '@/components/ui/button'
import { Input } from '@/components/ui/input'
import { ApiError } from '@/lib/api'
import { CapacityValue } from './CapacityValue'
import { membersApi } from './members-api'
import type { ProjectMember } from './member-types'

// US-025 / FR-075: Yönetici üyenin kapasitesini tanımlar; boş bırakılırsa sınır kalkar (sözleşme 5.11, US-044)
export function MemberCapacityEditor({ projectId, member }: { projectId: number; member: ProjectMember }) {
  const queryClient = useQueryClient()
  const [editing, setEditing] = useState(false)
  const [value, setValue] = useState('')
  const [error, setError] = useState<string | null>(null)

  const update = useMutation({
    mutationFn: (capacity: number | null) =>
      membersApi.update(projectId, member.user.id, { capacity_points: capacity }),
    // Hata alanın altında gösterilir
    meta: { skipForbiddenToast: true },
    onSuccess: (updated) => {
      setEditing(false)
      setError(null)
      void queryClient.invalidateQueries({ queryKey: ['projects', 'members', projectId] })
      toast.success(
        updated.capacity_points === null
          ? `${member.user.full_name} için kapasite sınırı kaldırıldı.`
          : `${member.user.full_name} kapasitesi ${updated.capacity_points} puan olarak kaydedildi.`,
      )
    },
    onError: (failure) => {
      setError(
        failure instanceof ApiError
          ? (failure.fields?.capacity_points ?? failure.message)
          : 'Kapasite kaydedilemedi. Lütfen tekrar dene.',
      )
    },
  })

  const startEditing = () => {
    setValue(member.capacity_points === null ? '' : String(member.capacity_points))
    setError(null)
    setEditing(true)
  }

  const handleSubmit = (event: FormEvent) => {
    event.preventDefault()
    const trimmed = value.trim()
    if (trimmed === '') {
      update.mutate(null)
      return
    }
    if (!/^\d+$/.test(trimmed) || Number(trimmed) <= 0) {
      setError('Kapasite pozitif bir tam sayı olmalıdır.')
      return
    }
    update.mutate(Number(trimmed))
  }

  if (!editing) {
    return (
      <span className="flex items-center gap-1">
        <CapacityValue points={member.capacity_points} />
        <Button
          variant="ghost"
          size="icon"
          className="size-7 text-muted-foreground"
          onClick={startEditing}
          aria-label={`${member.user.full_name} kapasitesini düzenle`}
        >
          <PencilIcon />
        </Button>
      </span>
    )
  }

  const inputId = `capacity-${member.user.id}`
  return (
    <form onSubmit={handleSubmit} className="grid gap-1" noValidate>
      <span className="flex items-center gap-1">
        <label htmlFor={inputId} className="sr-only">
          {member.user.full_name} kapasitesi (puan)
        </label>
        <Input
          id={inputId}
          type="number"
          inputMode="numeric"
          min={1}
          placeholder="Sınırsız"
          value={value}
          onChange={(event) => setValue(event.target.value)}
          onKeyDown={(event) => event.key === 'Escape' && setEditing(false)}
          aria-invalid={!!error}
          className="h-8 w-24"
          autoFocus
        />
        <Button type="submit" size="icon" className="size-8" disabled={update.isPending} aria-label="Kapasiteyi kaydet">
          {update.isPending ? <Loader2Icon className="animate-spin" /> : <CheckIcon />}
        </Button>
        <Button
          type="button"
          variant="ghost"
          size="icon"
          className="size-8"
          disabled={update.isPending}
          onClick={() => setEditing(false)}
          aria-label="Düzenlemeyi iptal et"
        >
          <XIcon />
        </Button>
      </span>
      {error ? (
        <span role="alert" className="text-xs text-destructive">
          {error}
        </span>
      ) : (
        <span className="text-xs text-muted-foreground">Boş bırakılırsa sınır yok</span>
      )}
    </form>
  )
}
